"""Fixtures for tests that need a migrated Postgres (TEST_DATABASE_URL)."""

import os
from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from core.config import to_psycopg_url
from core.db.engine import build_engine
from core.db.models import Chunk, Document
from tests.fakes import fake_embed

SHORT_NAME = "tst-2025"
ACT_NAME = "Test Tax Act 2025"

S14_BODY = (
    "(1) An employer shall file monthly returns of tax deducted under the pay as you earn "
    "system with the relevant tax authority not later than the tenth day of the following month."
)
S30_BODY = "Rent paid on the main residence is deductible up to the statutory limit each year."
S40_PART_1 = "(1) A person who fails to register for tax commits an offence under this Act."
S40_PART_2 = "(2) The penalty for the offence is a fine payable to the relevant tax authority."
SCHEDULE_BODY = "Table of rates applicable to chargeable income in the relevant year of assessment."
SEEDED = [
    # (section_key, number, title, part, chapter, pages, body)
    ("tst-2025-s14", "14", "Employer returns", "PART II", "CHAPTER TWO", (3, 3), S14_BODY),
    ("tst-2025-s30", "30", "Eligible deductions", "PART II", "CHAPTER TWO", (5, 5), S30_BODY),
    ("tst-2025-s40", "40", "Failure to register", "PART III", None, (7, 7), S40_PART_1),
    ("tst-2025-s40", "40", "Failure to register", "PART III", None, (7, 8), S40_PART_2),
    ("tst-2025-sch4", "Fourth Schedule", None, None, None, (9, 9), SCHEDULE_BODY),
]


def label(number: str) -> str:
    return f"Section {number}" if number[:1].isdigit() else number


@pytest.fixture(scope="session")
def database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set")
    return to_psycopg_url(url)


@pytest.fixture
def engine(database_url: str) -> Iterator[Engine]:
    engine = build_engine(database_url)
    wipe(engine)
    yield engine
    wipe(engine)


@pytest.fixture
def seeded(engine: Engine) -> Engine:
    with Session(engine) as session, session.begin():
        document = Document(
            act_name=ACT_NAME,
            short_name=SHORT_NAME,
            source_file="test.pdf",
            year=2025,
            source_version="fixture",
        )
        session.add(document)
        session.flush()
        for index, (key, number, title, part, chapter, pages, body) in enumerate(SEEDED):
            header = f"{ACT_NAME}, {label(number)}" + (f": {title}" if title else "")
            content = f"{header}\n{body}"
            session.add(
                Chunk(
                    document_id=document.id,
                    chunk_index=index,
                    section_key=key,
                    part=part,
                    chapter=chapter,
                    section_number=number,
                    section_title=title,
                    page_start=pages[0],
                    page_end=pages[1],
                    content=content,
                    embedding=fake_embed(content),
                )
            )
    return engine


def wipe(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM documents WHERE short_name = :n"), {"n": SHORT_NAME})
        conn.execute(text("DELETE FROM queries WHERE ip_hash LIKE 'test-%'"))
        conn.execute(text("DELETE FROM rate_limits WHERE ip_hash LIKE 'test-%'"))
