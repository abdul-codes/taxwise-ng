import os
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import Engine, text

from core.ratelimit import LIMIT_PER_HOUR, check_rate_limit

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set"),
]


def count(engine: Engine, ip_hash: str) -> int:
    with engine.connect() as conn:
        total = conn.execute(
            text("SELECT coalesce(sum(count), 0) FROM rate_limits WHERE ip_hash = :h"),
            {"h": ip_hash},
        ).scalar_one()
    return int(total)


def test_the_21st_request_is_refused(engine: Engine) -> None:
    decisions = [check_rate_limit(engine, "test-rl-a") for _ in range(LIMIT_PER_HOUR + 1)]
    assert all(d.allowed for d in decisions[:LIMIT_PER_HOUR])
    assert not decisions[-1].allowed
    assert 1 <= decisions[-1].retry_after <= 3600


def test_limits_are_per_ip(engine: Engine) -> None:
    for _ in range(LIMIT_PER_HOUR + 1):
        check_rate_limit(engine, "test-rl-b")
    assert check_rate_limit(engine, "test-rl-c").allowed


def test_concurrent_requests_cannot_race_past_the_limit(engine: Engine) -> None:
    with ThreadPoolExecutor(max_workers=16) as pool:
        decisions = list(pool.map(lambda _: check_rate_limit(engine, "test-rl-d"), range(40)))
    assert sum(d.allowed for d in decisions) == LIMIT_PER_HOUR
    assert count(engine, "test-rl-d") == 40


def test_retry_after_reaches_the_end_of_the_hour(engine: Engine) -> None:
    with engine.connect() as conn:
        expected = conn.execute(
            text("SELECT EXTRACT(EPOCH FROM date_trunc('hour', now()) + interval '1 hour' - now())")
        ).scalar_one()
    decision = check_rate_limit(engine, "test-rl-e")
    assert abs(decision.retry_after - float(expected)) <= 2


def test_old_windows_are_swept_on_a_sampled_request(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO rate_limits VALUES ('test-rl-old', now() - interval '5 hours', 3), "
                "('test-rl-recent', date_trunc('hour', now()) - interval '1 hour', 3)"
            )
        )
    check_rate_limit(engine, "test-rl-f", random_value=lambda: 0.99)  # not sampled
    assert count(engine, "test-rl-old") == 3
    check_rate_limit(engine, "test-rl-f", random_value=lambda: 0.0)  # sampled
    assert count(engine, "test-rl-old") == 0
    assert count(engine, "test-rl-recent") == 3
