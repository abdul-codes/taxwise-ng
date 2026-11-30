"""Request-scoped dependencies. Tests replace these through app.dependency_overrides."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from core import embeddings
from core.config import Settings, get_settings
from core.db.engine import get_engine
from core.llm.deepseek import DeepSeekProvider
from core.llm.provider import LLMProvider
from core.retrieval.search import EmbedQuery


def client_ip(request: Request) -> str:
    """First x-forwarded-for entry (set by Vercel), else the socket peer."""
    forwarded = request.headers.get("x-forwarded-for", "")
    first = forwarded.split(",")[0].strip()
    if first:
        return first
    return request.client.host if request.client else "unknown"


def settings_dep() -> Settings:
    return get_settings()


def engine_dep() -> Engine:
    return get_engine()


def session_dep(engine: Annotated[Engine, Depends(engine_dep)]) -> Iterator[Session]:
    with Session(engine) as session:
        yield session


def provider_dep() -> LLMProvider | None:
    """None when no API key is configured; the route turns that into a 503."""
    settings = get_settings()
    if not settings.deepseek_api_key:
        return None
    return DeepSeekProvider(settings.deepseek_api_key, settings.deepseek_model)


def embed_query_dep() -> EmbedQuery:
    return embeddings.get_embedder().embed_query
