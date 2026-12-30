"""The worker: takes event ids from the queue and sends the webhooks."""

import json
import logging
import time

import httpx

from courier import queue
from courier.config import settings
from courier.db import connect, create_tables
from courier.signing import sign

log = logging.getLogger("courier.worker")


def send(event: dict) -> str | None:
    """POST one webhook. Returns None if it worked, or the reason it did not."""
    body = json.dumps(event["payload"]).encode()
    timestamp = int(time.time())
    headers = {
        "Content-Type": "application/json",
        "Webhook-Id": str(event["id"]),
        "Webhook-Timestamp": str(timestamp),
        "Webhook-Signature": sign(event["secret"], timestamp, body),
    }
    try:
        reply = httpx.post(
            event["url"], content=body, headers=headers, timeout=settings.delivery_timeout_seconds
        )
    except (httpx.HTTPError, httpx.InvalidURL) as error:
        return f"{type(error).__name__}: {error}"
    return None if reply.is_success else f"Receiver answered {reply.status_code}"


def deliver(event_id: str) -> None:
    with connect() as conn:
        event = conn.execute(
            """
            SELECT events.id, events.payload, events.status, endpoints.url, endpoints.secret
            FROM events JOIN endpoints ON endpoints.id = events.endpoint_id
            WHERE events.id = %s
            """,
            (event_id,),
        ).fetchone()
    if event is None or event["status"] == "delivered":
        return

    error = send(event)
    status = "failed" if error else "delivered"
    with connect() as conn:
        conn.execute(
            """
            UPDATE events
            SET status = %(status)s, attempts = attempts + 1, last_error = %(error)s,
                delivered_at = CASE WHEN %(status)s = 'delivered' THEN now() END
            WHERE id = %(id)s
            """,
            {"status": status, "error": error, "id": event_id},
        )
    log.info("event %s: %s %s", event_id, status, error or "")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    create_tables()
    log.info("waiting for events")
    while True:
        event_id = queue.pop()
        if event_id:
            deliver(event_id)


if __name__ == "__main__":
    main()
