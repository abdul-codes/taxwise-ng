from sqlalchemy.pool import NullPool

from core.db.engine import build_engine


def test_engine_uses_null_pool() -> None:
    engine = build_engine("postgresql+psycopg://u:p@localhost/db")
    assert isinstance(engine.pool, NullPool)
