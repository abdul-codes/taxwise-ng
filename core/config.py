"""Application settings. The only place a database URL is rewritten for psycopg 3."""

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DRIVER_PREFIXES = ("postgresql://", "postgres://")
_PSYCOPG_PREFIX = "postgresql+psycopg://"


def to_psycopg_url(url: str) -> str:
    """Point a plain Postgres URL at the psycopg 3 driver; leave other URLs alone."""
    for prefix in _DRIVER_PREFIXES:
        if url.startswith(prefix):
            return _PSYCOPG_PREFIX + url[len(prefix) :]
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    # Migrations and ingest only; the API itself never needs it.
    direct_database_url: str | None = None
    # Needed only by /api/ask, which answers 503 while either is empty.
    deepseek_api_key: str = ""
    deepseek_model: str = "deepseek-flash"
    ip_hash_salt: str = ""

    @field_validator("database_url", "direct_database_url")
    @classmethod
    def _use_psycopg_driver(cls, value: str | None) -> str | None:
        return None if value is None else to_psycopg_url(value)


@lru_cache
def get_settings() -> Settings:
    return Settings()
