"""Redis: a fast to-do list of event ids. The events themselves live in Postgres."""

import redis

from courier.config import settings

QUEUE = "courier:deliveries"
client = redis.Redis.from_url(settings.redis_url, decode_responses=True)


def push(event_id: str) -> None:
    client.lpush(QUEUE, event_id)


def pop(wait_seconds: int = 2) -> str | None:
    """Take the oldest event id, waiting briefly if the queue is empty."""
    item = client.brpop([QUEUE], timeout=wait_seconds)
    return item[1] if item else None
