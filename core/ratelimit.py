"""Per-IP hourly limit for /api/ask, kept in Postgres so every instance shares it."""

import hashlib
import hmac
import math
import random
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import Engine, text

LIMIT_PER_HOUR = 20
CLEANUP_PROBABILITY = 0.02

# One atomic statement: concurrent requests cannot both read the same count.
# The second column is the seconds left in the current window.
_HIT_SQL = text(
    """
    INSERT INTO rate_limits (ip_hash, window_start, count)
    VALUES (:ip_hash, date_trunc('hour', now()), 1)
    ON CONFLICT (ip_hash, window_start)
    DO UPDATE SET count = rate_limits.count + 1
    RETURNING count,
      EXTRACT(EPOCH FROM (date_trunc('hour', now()) + interval '1 hour' - now()))
    """
)
_CLEANUP_SQL = text("DELETE FROM rate_limits WHERE window_start < now() - interval '2 hours'")


@dataclass(frozen=True)
class RateDecision:
    allowed: bool
    retry_after: int  # whole seconds until the window ends


def hash_ip(ip: str, salt: str) -> str:
    return hmac.new(salt.encode(), ip.encode(), hashlib.sha256).hexdigest()


def check_rate_limit(
    engine: Engine,
    ip_hash: str,
    limit: int = LIMIT_PER_HOUR,
    random_value: Callable[[], float] = random.random,
) -> RateDecision:
    """Count this request and say whether it is within the limit."""
    with engine.begin() as conn:
        count, seconds_left = conn.execute(_HIT_SQL, {"ip_hash": ip_hash}).one()
        # Old windows are swept on a random sample of requests, not on every one.
        if random_value() < CLEANUP_PROBABILITY:
            conn.execute(_CLEANUP_SQL)
    return RateDecision(count <= limit, max(1, math.ceil(seconds_left)))
