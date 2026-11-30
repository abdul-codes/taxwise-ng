"""Needs a migrated Postgres: TEST_DATABASE_URL=postgresql://... pytest -m integration."""

import os
from collections.abc import Iterator, Sequence

import pytest
from sqlalchemy import Engine, func, select, text

from core.config import to_psycopg_url
from core.db.engine import build_engine
from core.db.models import EMBEDDING_DIM, Chunk, Document
from ingest.chunk import Limits
from ingest.pipeline import DocumentResult, process_pages
from ingest.store import embed_chunks, store_document
from tests.ingest_support import (
    SHORT_NAME,
    entry,
    fixture_pages,
    fixture_text,
    pages_from_text,
    word_count,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set"),
]

LIMITS = Limits(max_tokens=60, hard_cap=70, min_tokens=20)


def fake_embed(texts: Sequence[str]) -> list[list[float]]:
    return [[(len(t) % 10) / 10] * EMBEDDING_DIM for t in texts]


@pytest.fixture
def engine() -> Iterator[Engine]:
    engine = build_engine(to_psycopg_url(os.environ["TEST_DATABASE_URL"]))
    clean(engine)
    yield engine
    clean(engine)


def clean(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM documents WHERE short_name = :n"), {"n": SHORT_NAME})


def ingest(engine: Engine, result: DocumentResult) -> int:
    vectors = embed_chunks(result.chunks, fake_embed)
    return store_document(engine, result.entry, result.chunks, vectors)


def snapshot(engine: Engine) -> list[tuple[int, str, str]]:
    with engine.connect() as conn:
        rows = conn.execute(
            select(Chunk.chunk_index, Chunk.section_key, Chunk.content)
            .join(Document)
            .where(Document.short_name == SHORT_NAME)
            .order_by(Chunk.chunk_index)
        ).all()
    return [(r[0], r[1], r[2]) for r in rows]


def test_ingesting_twice_gives_identical_rows(engine: Engine) -> None:
    result = process_pages(fixture_pages(), entry(), word_count, LIMITS)
    first_id = ingest(engine, result)
    first = snapshot(engine)
    second_id = ingest(engine, result)
    second = snapshot(engine)

    assert first_id == second_id  # upserted on short_name, not duplicated
    assert len(first) == len(result.chunks) > 12
    assert [(i, key) for i, key, _ in second] == [(i, key) for i, key, _ in first]
    assert second == first
    with engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(Document)).scalar_one() == 1
        stored = conn.execute(
            select(func.count()).select_from(Chunk).where(Chunk.document_id == second_id)
        ).scalar_one()
        indexed = conn.execute(
            text("SELECT count(*) FROM chunks WHERE document_id = :d AND tsv IS NOT NULL"),
            {"d": second_id},
        ).scalar_one()
    assert stored == indexed == len(result.chunks)


def test_reingest_replaces_stale_chunks_and_updates_the_document(engine: Engine) -> None:
    ingest(engine, process_pages(fixture_pages(), entry(), word_count, LIMITS))
    trimmed = pages_from_text(fixture_text().replace("SCHEDULES\nFirst Schedule", "xx"))
    newer = entry(source_version="second copy")
    result = process_pages(trimmed, newer, word_count, LIMITS)
    ingest(engine, result)

    keys = {key for _, key, _ in snapshot(engine)}
    assert not any("sch" in key for key in keys)
    with engine.connect() as conn:
        version = conn.execute(
            select(Document.source_version).where(Document.short_name == SHORT_NAME)
        ).scalar_one()
    assert version == "second copy"


def test_failed_insert_rolls_back_the_old_chunks(engine: Engine) -> None:
    result = process_pages(fixture_pages(), entry(), word_count, LIMITS)
    ingest(engine, result)
    before = snapshot(engine)
    wrong_dimension = [[0.0] * 3 for _ in result.chunks]
    with pytest.raises(Exception, match="dimension"):
        store_document(engine, result.entry, result.chunks, wrong_dimension)
    assert snapshot(engine) == before
