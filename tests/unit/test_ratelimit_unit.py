import hashlib
import hmac

from core.ratelimit import hash_ip


def test_hash_is_hmac_sha256_hex() -> None:
    expected = hmac.new(b"salt", b"203.0.113.9", hashlib.sha256).hexdigest()
    assert hash_ip("203.0.113.9", "salt") == expected


def test_hash_is_stable_salted_and_hides_the_ip() -> None:
    assert hash_ip("1.2.3.4", "a") == hash_ip("1.2.3.4", "a")
    assert hash_ip("1.2.3.4", "a") != hash_ip("1.2.3.4", "b")
    assert hash_ip("1.2.3.4", "a") != hash_ip("1.2.3.5", "a")
    assert "1.2.3.4" not in hash_ip("1.2.3.4", "a")
