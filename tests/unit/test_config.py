import pytest

from core.config import Settings, to_psycopg_url


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("postgresql://u:p@h/db?sslmode=require", "postgresql+psycopg://u:p@h/db?sslmode=require"),
        ("postgres://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
        ("postgresql+psycopg://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
    ],
)
def test_to_psycopg_url(raw: str, expected: str) -> None:
    assert to_psycopg_url(raw) == expected


def test_settings_rewrite_both_urls() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql://a/db",
        direct_database_url="postgresql://b/db",
    )
    assert settings.database_url == "postgresql+psycopg://a/db"
    assert settings.direct_database_url == "postgresql+psycopg://b/db"


def test_settings_require_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValueError, match="database_url"):
        Settings(_env_file=None)
