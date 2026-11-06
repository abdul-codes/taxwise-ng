"""SQLAlchemy engine for the pooled (PgBouncer, transaction mode) Neon endpoint."""

from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.pool import NullPool

from core.config import get_settings


def build_engine(url: str) -> Engine:
    """NullPool: PgBouncer already pools. prepare_threshold=None: transaction mode
    breaks psycopg 3's automatic server-side prepared statements."""
    return create_engine(url, poolclass=NullPool, connect_args={"prepare_threshold": None})


@lru_cache
def get_engine() -> Engine:
    return build_engine(get_settings().database_url)
