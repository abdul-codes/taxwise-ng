"""Alembic environment. Uses DIRECT_DATABASE_URL: never run migrations through the pooler."""

from logging.config import fileConfig
from typing import Any

from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool
from sqlalchemy.sql.schema import SchemaItem

from core.config import get_settings
from core.db.models import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata

# Objects created by raw SQL in 0001 that autogenerate cannot compare faithfully.
_IGNORED_INDEXES = {"chunks_embedding_hnsw", "chunks_tsv_gin"}
_IGNORED_COLUMNS = {("chunks", "tsv")}


def include_object(
    obj: SchemaItem, name: str | None, type_: str, reflected: bool, compare_to: Any
) -> bool:
    if type_ == "index" and name in _IGNORED_INDEXES:
        return False
    if type_ == "column":
        table = getattr(getattr(obj, "table", None), "name", None)
        return (table, name) not in _IGNORED_COLUMNS
    return True


def _direct_url() -> str:
    url = get_settings().direct_database_url
    if not url:
        raise RuntimeError("DIRECT_DATABASE_URL is required to run migrations")
    return url


def run_migrations_offline() -> None:
    context.configure(
        url=_direct_url(),
        target_metadata=target_metadata,
        include_object=include_object,
        literal_binds=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_direct_url(), poolclass=NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=include_object,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
