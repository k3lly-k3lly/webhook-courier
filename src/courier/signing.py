"""Signatures let a receiver check that a webhook is really from us and unchanged."""

import hashlib
import hmac
import time


def sign(secret: str, timestamp: int, body: bytes) -> str:
    message = f"{timestamp}.".encode() + body
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def verify(
    secret: str, timestamp: int, body: bytes, signature: str, max_age_seconds: int = 300
) -> bool:
    if abs(time.time() - timestamp) > max_age_seconds:
        return False  # An old message may be a recording that someone is replaying.
    # compare_digest takes the same time for any wrong guess, so timing leaks nothing.
    return hmac.compare_digest(sign(secret, timestamp, body), signature)
