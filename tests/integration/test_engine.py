"""Needs a real Postgres: TEST_DATABASE_URL=postgresql://... pytest -m integration."""

import os

import pytest
from sqlalchemy import text

from core.config import to_psycopg_url
from core.db.engine import build_engine

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set"),
]


def test_no_server_side_prepared_statements() -> None:
    engine = build_engine(to_psycopg_url(os.environ["TEST_DATABASE_URL"]))
    with engine.connect() as conn:
        for _ in range(10):  # psycopg prepares after 5 executions by default
            conn.execute(text("SELECT 1")).scalar_one()
        count = conn.execute(text("SELECT count(*) FROM pg_prepared_statements")).scalar_one()
    assert count == 0
