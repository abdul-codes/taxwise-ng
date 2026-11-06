"""TEMPORARY: Phase 0 deployment spike endpoints. Remove before the end of Phase 1."""

import json
import time
from collections.abc import Iterator
from typing import Any

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from sqlalchemy import text

from core import embeddings
from core.db.engine import get_engine

router = APIRouter()

SAMPLE_TEXT = "Can I deduct my rent in Lagos?"
STREAM_EVENTS = 5
STREAM_INTERVAL_S = 0.5


def _ms_since(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 1)


@router.api_route("/embed", methods=["GET", "POST"])
def embed(q: str = SAMPLE_TEXT) -> dict[str, Any]:
    was_loaded = embeddings.is_loaded()
    start = time.perf_counter()
    embedder = embeddings.get_embedder()
    load_ms = _ms_since(start)

    start = time.perf_counter()
    vector = embedder.embed_query(q)
    embed_ms = _ms_since(start)
    return {"dim": len(vector), "was_loaded": was_loaded, "load_ms": load_ms, "embed_ms": embed_ms}


def _sse_ticks() -> Iterator[str]:
    started = time.time()
    for i in range(1, STREAM_EVENTS + 1):
        payload = json.dumps({"i": i, "elapsed_s": round(time.time() - started, 3)})
        yield f"event: tick\ndata: {payload}\n\n"
        time.sleep(STREAM_INTERVAL_S)
    yield "event: done\ndata: {}\n\n"


@router.get("/stream")
def stream() -> StreamingResponse:
    return StreamingResponse(
        _sse_ticks(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


@router.get("/db")
def db() -> dict[str, Any]:
    """Run one statement repeatedly, then count server-side prepared statements.

    psycopg 3 prepares a statement after 5 executions unless prepare_threshold=None,
    so a count of 0 shows the setting took effect.
    """
    start = time.perf_counter()
    with get_engine().connect() as conn:
        for _ in range(7):
            conn.execute(text("SELECT 1 AS one")).scalar_one()
        prepared = conn.execute(text("SELECT count(*) FROM pg_prepared_statements")).scalar_one()
        version = conn.execute(text("SHOW server_version")).scalar_one()
    return {"server_version": version, "prepared_statements": prepared, "ms": _ms_since(start)}
