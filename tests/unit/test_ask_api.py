"""Request handling that needs no database: validation and the 503/429 guards."""

from collections.abc import Iterator
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from api._routes import ask as ask_route
from api._routes.deps import client_ip, embed_query_dep, engine_dep, provider_dep, settings_dep
from api.index import app
from core.config import Settings
from core.ratelimit import RateDecision
from tests.fakes import FakeProvider, fake_embed

client = TestClient(app)


def settings(**overrides: str) -> Settings:
    values = {"database_url": "postgresql://u:p@localhost/x", "ip_hash_salt": "salt", **overrides}
    return Settings.model_validate(values)


@pytest.fixture(autouse=True)
def overrides() -> Iterator[None]:
    app.dependency_overrides[settings_dep] = lambda: settings()
    app.dependency_overrides[engine_dep] = lambda: object()
    app.dependency_overrides[provider_dep] = lambda: FakeProvider(["x"])
    app.dependency_overrides[embed_query_dep] = lambda: fake_embed
    yield
    app.dependency_overrides.clear()


@pytest.mark.parametrize("question", ["", "  ab  ", "x" * 501, None, 7])
def test_invalid_question_is_422(question: object) -> None:
    assert client.post("/api/ask", json={"question": question}).status_code == 422
    assert client.post("/api/ask", json={}).status_code == 422


def test_missing_api_key_is_503() -> None:
    app.dependency_overrides[provider_dep] = lambda: None
    response = client.post("/api/ask", json={"question": "valid question"})
    assert response.status_code == 503
    assert "detail" in response.json()


def test_missing_salt_is_503() -> None:
    app.dependency_overrides[settings_dep] = lambda: settings(ip_hash_salt="")
    assert client.post("/api/ask", json={"question": "valid question"}).status_code == 503


def test_over_limit_is_429_with_retry_after_before_any_work(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ask_route, "check_rate_limit", lambda *_: RateDecision(False, 1800))
    provider = FakeProvider(["x"])
    app.dependency_overrides[provider_dep] = lambda: provider
    response = client.post("/api/ask", json={"question": "valid question"})
    assert response.status_code == 429
    assert response.headers["retry-after"] == "1800"
    assert "30 minutes" in response.json()["detail"]
    assert provider.calls == []


def test_client_ip_uses_first_forwarded_value() -> None:
    probe = FastAPI()

    @probe.get("/ip")
    def read_ip(ip: Annotated[str, Depends(client_ip)]) -> dict[str, str]:
        return {"ip": ip}

    probe_client = TestClient(probe)
    forwarded = probe_client.get("/ip", headers={"x-forwarded-for": "203.0.113.5, 10.0.0.1"})
    assert forwarded.json() == {"ip": "203.0.113.5"}
    assert probe_client.get("/ip").json() == {"ip": "testclient"}
