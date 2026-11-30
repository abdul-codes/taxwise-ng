import json
import logging
from collections.abc import Iterator
from itertools import chain
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, StringConstraints
from sqlalchemy import Engine

from api._routes.deps import (
    client_ip,
    embed_query_dep,
    engine_dep,
    provider_dep,
    settings_dep,
)
from core.ask.citations import citation_dicts
from core.ask.service import (
    STREAM_ERROR_MESSAGE,
    AnswerUnavailable,
    CitationsEvent,
    DoneEvent,
    ErrorEvent,
    Event,
    TokenEvent,
    ask_question,
)
from core.config import Settings
from core.llm.provider import LLMProvider
from core.ratelimit import check_rate_limit, hash_ip
from core.retrieval.search import EmbedQuery

logger = logging.getLogger(__name__)
router = APIRouter()

SSE_HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "X-Accel-Buffering": "no",
}
UNAVAILABLE = "The answer service is unavailable right now. Please try again shortly."


class AskRequest(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


def _payload(event: Event) -> tuple[str, dict[str, Any]]:
    match event:
        case TokenEvent(text):
            return "token", {"text": text}
        case CitationsEvent(citations, confidence):
            return "citations", {"citations": citation_dicts(citations), "confidence": confidence}
        case DoneEvent(query_id):
            return "done", {"query_id": query_id}
        case ErrorEvent(message):
            return "error", {"message": message}


def _frame(event: Event) -> str:
    name, data = _payload(event)
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"


def _sse(events: Iterator[Event]) -> Iterator[str]:
    try:
        for event in events:
            yield _frame(event)
    except Exception:
        logger.exception("ask stream failed")
        yield _frame(ErrorEvent(STREAM_ERROR_MESSAGE))


def _collect(events: Iterator[Event]) -> dict[str, Any]:
    tokens: list[str] = []
    result: dict[str, Any] = {}
    for event in events:
        match event:
            case TokenEvent(text):
                tokens.append(text)
            case CitationsEvent(citations, confidence):
                result["citations"] = citation_dicts(citations)
                result["confidence"] = confidence
            case DoneEvent(query_id):
                result["query_id"] = query_id
            case ErrorEvent():
                raise HTTPException(503, UNAVAILABLE)
    return {"answer": "".join(tokens), **result}


def _rate_limit_message(retry_after: int) -> str:
    minutes = max(1, round(retry_after / 60))
    unit = "minute" if minutes == 1 else "minutes"
    return (
        "You have reached the limit of 20 questions per hour. "
        f"Please try again in {minutes} {unit}."
    )


@router.post("/ask", response_model=None)
def ask(
    body: AskRequest,
    settings: Annotated[Settings, Depends(settings_dep)],
    engine: Annotated[Engine, Depends(engine_dep)],
    provider: Annotated[LLMProvider | None, Depends(provider_dep)],
    embed_query: Annotated[EmbedQuery, Depends(embed_query_dep)],
    ip: Annotated[str, Depends(client_ip)],
    stream: bool = True,
) -> StreamingResponse | dict[str, Any]:
    if provider is None or not settings.ip_hash_salt:
        raise HTTPException(503, UNAVAILABLE)

    ip_hash = hash_ip(ip, settings.ip_hash_salt)
    decision = check_rate_limit(engine, ip_hash)  # before embedding, so abuse stays cheap
    if not decision.allowed:
        raise HTTPException(
            429,
            _rate_limit_message(decision.retry_after),
            headers={"Retry-After": str(decision.retry_after)},
        )

    events = ask_question(body.question, ip_hash, engine, provider, embed_query)
    try:
        # Pulling the first event surfaces a model failure while a 503 is still possible.
        first = next(events)
    except AnswerUnavailable as exc:
        raise HTTPException(503, UNAVAILABLE) from exc
    all_events = chain([first], events)
    if not stream:
        return _collect(all_events)
    return StreamingResponse(_sse(all_events), media_type="text/event-stream", headers=SSE_HEADERS)
