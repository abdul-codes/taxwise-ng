import os

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from core.retrieval.search import fulltext_search, retrieve, vector_search
from tests.fakes import fake_embed

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set"),
]

SENTENCE_QUERY = "Where should an employer file monthly returns and pay the tax penalty?"


def keys(session: Session, ids: list[int]) -> list[str]:
    rows = session.execute(
        text("SELECT id, section_key FROM chunks WHERE id = ANY(:ids)"), {"ids": ids}
    ).all()
    by_id: dict[int, str] = {row[0]: row[1] for row in rows}
    return [by_id[i] for i in ids]


def test_or_full_text_finds_a_sentence_style_query_that_and_misses(seeded: Engine) -> None:
    with Session(seeded) as session:
        and_hits = session.execute(
            text("SELECT id FROM chunks WHERE tsv @@ plainto_tsquery('english', :q)"),
            {"q": SENTENCE_QUERY},
        ).all()
        assert and_hits == []  # no single chunk holds every term
        hits = keys(session, fulltext_search(session, SENTENCE_QUERY))
    assert hits[0] == "tst-2025-s14"
    assert "tst-2025-s40" in hits  # matches on "penalty" alone


def test_all_stop_word_question_has_no_full_text_hits(seeded: Engine) -> None:
    with Session(seeded) as session:
        assert fulltext_search(session, "what is it to be or not to be") == []


def test_vector_search_ranks_the_closest_chunk_first(seeded: Engine) -> None:
    with Session(seeded) as session:
        ids = vector_search(session, fake_embed("rent paid on the main residence deductible"))
        assert keys(session, ids)[0] == "tst-2025-s30"


def test_retrieve_fuses_both_searches(seeded: Engine) -> None:
    with Session(seeded) as session:
        chunks = retrieve(session, SENTENCE_QUERY, fake_embed)
    assert chunks[0].section_key == "tst-2025-s14"
    assert chunks[0].act_name == "Test Tax Act 2025"
    assert len({c.id for c in chunks}) == len(chunks) <= 8


def test_retrieve_with_only_stop_words_falls_back_to_vector(seeded: Engine) -> None:
    with Session(seeded) as session:
        assert retrieve(session, "what is it to be or not to be", fake_embed)
