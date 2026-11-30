"""One question, start to finish, as a stream of typed events."""

import logging
import time
from collections.abc import Iterator
from dataclasses import dataclass

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from core.ask.citations import Citation, citation_dicts, validate_citations
from core.ask.stream_parser import StreamParser
from core.db.models import Query
from core.llm.prompt import build_prompt
from core.llm.provider import LLMError, LLMProvider
from core.retrieval.search import EmbedQuery, retrieve

logger = logging.getLogger(__name__)

DISCLAIMER = "General information, not professional tax advice."
STREAM_ERROR_MESSAGE = "The answer could not be completed. Please try again."


class AnswerUnavailable(Exception):
    """The model failed before any text was produced."""


@dataclass(frozen=True)
class TokenEvent:
    text: str


@dataclass(frozen=True)
class CitationsEvent:
    citations: list[Citation]
    confidence: str


@dataclass(frozen=True)
class DoneEvent:
    query_id: int


@dataclass(frozen=True)
class ErrorEvent:
    message: str


Event = TokenEvent | CitationsEvent | DoneEvent | ErrorEvent


def _log_query(
    engine: Engine,
    *,
    question: str,
    chunk_ids: list[int],
    answer: str,
    citations: list[Citation],
    confidence: str,
    latency_ms: int,
    ip_hash: str,
) -> int:
    row = Query(
        question=question,
        retrieved_chunk_ids=chunk_ids,
        answer=answer,
        citations=citation_dicts(citations),
        confidence=confidence,
        latency_ms=latency_ms,
        ip_hash=ip_hash,
    )
    with Session(engine) as session, session.begin():
        session.add(row)
        session.flush()
        return row.id


def ask_question(
    question: str,
    ip_hash: str,
    engine: Engine,
    provider: LLMProvider,
    embed_query: EmbedQuery,
) -> Iterator[Event]:
    """Yield token events, then citations, then done (or error).

    Raises AnswerUnavailable, before yielding anything, if the model fails at the start.
    The queries row is written before `done` so the event can carry its id.
    """
    started = time.perf_counter()
    with Session(engine) as session:
        chunks = retrieve(session, question, embed_query)
    system, user = build_prompt(question, chunks)

    parser = StreamParser()
    parts: list[str] = []
    try:
        for delta in provider.stream(system, user):
            ready = parser.feed(delta)
            if ready:
                parts.append(ready)
                yield TokenEvent(ready)
    except LLMError as exc:
        logger.warning("LLM stream failed: %s", exc)
        if not parts:
            raise AnswerUnavailable from exc
        yield ErrorEvent(STREAM_ERROR_MESSAGE)
        return

    rest, tail = parser.finish()
    if rest:
        parts.append(rest)
        yield TokenEvent(rest)
    if not parts:
        raise AnswerUnavailable("the model returned no text")
    citations, confidence = validate_citations(tail.citations, tail.confidence, chunks)

    # The disclaimer comes from the server, never from the model.
    disclaimer = (f"\n\n{DISCLAIMER}") if parts else DISCLAIMER
    parts.append(disclaimer)
    yield TokenEvent(disclaimer)
    yield CitationsEvent(citations, confidence)

    query_id = _log_query(
        engine,
        question=question,
        chunk_ids=[chunk.id for chunk in chunks],
        answer="".join(parts),
        citations=citations,
        confidence=confidence,
        latency_ms=round((time.perf_counter() - started) * 1000),
        ip_hash=ip_hash,
    )
    yield DoneEvent(query_id)
