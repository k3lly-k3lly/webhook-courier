"""Decides how long to wait before trying a failed delivery again."""

import random

from courier.config import settings


def delay_seconds(attempts: int) -> float:
    """Seconds to wait after this many attempts: the wait doubles each time."""
    full = min(settings.retry_base_seconds * 2 ** (attempts - 1), settings.retry_max_seconds)
    # Random "jitter" spreads retries out, so a receiver that has just come back
    # is not hit by every waiting event in the same second.
    return full * random.uniform(0.5, 1.0)
