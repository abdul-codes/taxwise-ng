import json
import os
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from api._routes.deps import embed_query_dep, engine_dep, provider_dep, settings_dep
from api.index import app
from core.ask.service import DISCLAIMER
from core.config import Settings
from core.llm.prompt import SENTINEL
from core.ratelimit import hash_ip
from tests.fakes import FakeProvider, fake_embed
from tests.integration.conftest import S14_BODY, S30_BODY

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set"),
]

QUESTION = {"question": "When must an employer file monthly returns of tax?"}
GOOD_QUOTE = "file monthly returns of tax deducted under the pay as you earn system"
FABRICATED = "employers may ignore the tenth day deadline whenever they feel like it"


SALT = "test-salt"
used_hashes: set[str] = set()


def fresh_ip() -> str:
    return f"ip-{uuid.uuid4()}"


def reply(*citations: dict[str, str], confidence: str = "high") -> list[str]:
    tail = json.dumps({"citations": list(citations), "confidence": confidence})
    return ["An employer files ", "monthly returns", f" by the tenth.\n{SENTINEL}\n", tail]


def cite(section: str, quote: str) -> dict[str, str]:
    return {"act": "Test Tax Act 2025", "section": section, "quote": quote}


def parse_sse(body: str) -> list[tuple[str, dict[str, Any]]]:
    events = []
    for block in body.strip().split("\n\n"):
        name, data = block.split("\n")
        assert name.startswith("event: ") and data.startswith("data: ")
        events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return events


@pytest.fixture
def api(seeded: Engine) -> Iterator[TestClient]:
    settings = Settings.model_validate(
        {"database_url": "postgresql://u:p@localhost/x", "ip_hash_salt": SALT}
    )
    app.dependency_overrides[settings_dep] = lambda: settings
    app.dependency_overrides[engine_dep] = lambda: seeded
    app.dependency_overrides[embed_query_dep] = lambda: fake_embed
    yield TestClient(app)
    app.dependency_overrides.clear()
    with seeded.begin() as conn:
        for table in ("queries", "rate_limits"):
            conn.execute(
                text(f"DELETE FROM {table} WHERE ip_hash = ANY(:hashes)"),
                {"hashes": list(used_hashes)},
            )
    used_hashes.clear()


def use(provider: FakeProvider) -> None:
    app.dependency_overrides[provider_dep] = lambda: provider


def post(api: TestClient, params: str = "", **kwargs: Any) -> Any:
    # Each test gets its own IP, so rate-limit counts never leak between tests.
    ip = kwargs.pop("ip", None) or fresh_ip()
    used_hashes.add(hash_ip(ip, SALT))
    return api.post(f"/api/ask{params}", json=QUESTION, headers={"x-forwarded-for": ip}, **kwargs)


def test_stream_event_order_disclaimer_and_logged_row(api: TestClient, seeded: Engine) -> None:
    provider = FakeProvider(reply(cite("14", GOOD_QUOTE)))
    use(provider)
    ip = fresh_ip()
    response = post(api, ip=ip)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache, no-transform"
    assert response.headers["x-accel-buffering"] == "no"
    events = parse_sse(response.text)
    names = [name for name, _ in events]
    assert names[-1] == "done" and names[-2] == "citations"
    assert set(names[:-2]) == {"token"} and len(names) > 3
    text_out = "".join(data["text"] for name, data in events if name == "token")
    assert text_out == f"An employer files monthly returns by the tenth.\n\n{DISCLAIMER}"
    assert SENTINEL not in text_out

    citations = dict(events)["citations"]
    assert citations["confidence"] == "high"
    assert citations["citations"] == [
        {
            "act": "Test Tax Act 2025",
            "section": "14",
            "quote": GOOD_QUOTE,
            "section_key": "tst-2025-s14",
        }
    ]
    query_id = dict(events)["done"]["query_id"]
    with seeded.connect() as conn:
        row = (
            conn.execute(text("SELECT * FROM queries WHERE id = :i"), {"i": query_id})
            .mappings()
            .one()
        )
    assert row["question"] == QUESTION["question"]
    assert row["answer"] == text_out
    assert row["confidence"] == "high"
    assert row["citations"] == citations["citations"]
    assert len(row["retrieved_chunk_ids"]) >= 1
    assert row["latency_ms"] >= 0
    assert row["ip_hash"] == hash_ip(ip, SALT)
    assert provider.calls and QUESTION["question"] in provider.calls[0][1]


def test_stream_and_non_stream_agree(api: TestClient) -> None:
    script = reply(cite("14", GOOD_QUOTE), cite("30", FABRICATED), confidence="high")
    use(FakeProvider(script))
    streamed = parse_sse(post(api).text)
    plain = post(api, "?stream=false").json()

    assert set(plain) == {"answer", "citations", "confidence", "query_id"}
    assert plain["answer"] == "".join(d["text"] for n, d in streamed if n == "token")
    assert plain["citations"] == dict(streamed)["citations"]["citations"]
    assert plain["confidence"] == dict(streamed)["citations"]["confidence"] == "medium"
    assert plain["answer"].endswith(DISCLAIMER)
    assert plain["query_id"] != dict(streamed)["done"]["query_id"]


def test_fabricated_and_misplaced_citations_are_dropped(api: TestClient) -> None:
    use(FakeProvider(reply(cite("14", FABRICATED), cite("30", GOOD_QUOTE))))
    body = post(api, "?stream=false").json()
    assert body["citations"] == []
    assert body["confidence"] == "low"


def test_missing_sentinel_still_returns_the_answer(api: TestClient) -> None:
    use(FakeProvider(["Employers file by the tenth."]))
    body = post(api, "?stream=false").json()
    assert body["answer"] == f"Employers file by the tenth.\n\n{DISCLAIMER}"
    assert body["citations"] == [] and body["confidence"] == "low"


def test_request_21_is_429_and_does_not_reach_the_model(api: TestClient) -> None:
    provider = FakeProvider(reply(cite("14", GOOD_QUOTE)))
    use(provider)
    ip = fresh_ip()
    statuses = [post(api, "?stream=false", ip=ip).status_code for _ in range(21)]
    assert statuses[:20] == [200] * 20
    assert statuses[20] == 429
    assert len(provider.calls) == 20
    last = post(api, "?stream=false", ip=ip)
    assert int(last.headers["retry-after"]) >= 1
    assert "20 questions per hour" in last.json()["detail"]


def test_model_failure_before_streaming_is_503(api: TestClient) -> None:
    use(FakeProvider(["x"], fail_after=0))
    assert post(api).status_code == 503
    assert post(api, "?stream=false").status_code == 503


def test_model_failure_mid_stream_is_an_error_event(api: TestClient) -> None:
    use(FakeProvider(["An employer files ", "returns ", "monthly."], fail_after=2))
    events = parse_sse(post(api).text)
    assert [n for n, _ in events][-1] == "error"
    assert "message" in events[-1][1]
    assert "done" not in dict(events)


def test_sources(api: TestClient) -> None:
    body = api.get("/api/sources").json()
    document = next(d for d in body["documents"] if d["short_name"] == "tst-2025")
    assert document["act_name"] == "Test Tax Act 2025"
    assert document["year"] == 2025
    assert document["effective_date"] is None
    assert document["source_version"] == "fixture"
    assert [s["section_key"] for s in document["sections"]] == [
        "tst-2025-s14",
        "tst-2025-s30",
        "tst-2025-s40",  # two chunks, one entry
        "tst-2025-sch4",
    ]
    assert document["sections"][0] == {
        "section_key": "tst-2025-s14",
        "section_number": "14",
        "section_title": "Employer returns",
        "part": "PART II",
        "chapter": "CHAPTER TWO",
    }
    assert document["sections"][3]["section_title"] is None


def test_section_rebuilds_content_without_repeating_headers(api: TestClient) -> None:
    body = api.get("/api/sections/tst-2025-s40").json()
    assert set(body) == {
        "section_key", "short_name", "act_name", "source_version", "section_number",
        "section_title", "part", "chapter", "page_start", "page_end", "content",
    }  # fmt: skip
    assert body["short_name"] == "tst-2025"
    assert body["page_start"] == 7 and body["page_end"] == 8
    assert body["content"].startswith("(1) A person who fails to register")
    assert body["content"].index("(1)") < body["content"].index("(2)")
    assert "Test Tax Act 2025" not in body["content"]
    assert api.get("/api/sections/tst-2025-s14").json()["content"] == S14_BODY
    assert api.get("/api/sections/tst-2025-s30").json()["content"] == S30_BODY


def test_unknown_section_is_404(api: TestClient) -> None:
    response = api.get("/api/sections/nope-s1")
    assert response.status_code == 404
    assert response.json() == {"detail": "Section not found"}
