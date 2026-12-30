"""The worker: takes event ids from the queue and sends the webhooks."""

import json
import logging
import time

import httpx

from courier import queue
from courier.config import settings
from courier.db import connect, create_tables
from courier.retry import delay_seconds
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


def claim(event_id: str) -> dict | None:
    """Reserve an event for this worker. Returns None if it is not ours to send.

    This is one UPDATE, so two workers can never claim the same event together.
    If we crash after this, next_attempt_at passes and the event is tried again.
    """
    with connect() as conn:
        return conn.execute(
            """
            UPDATE events
            SET attempts = attempts + 1,
                next_attempt_at = now() + make_interval(secs => %s)
            FROM endpoints
            WHERE events.id = %s AND endpoints.id = events.endpoint_id
              AND events.status = 'pending' AND events.next_attempt_at <= now()
            RETURNING events.id, events.payload, events.attempts, endpoints.url, endpoints.secret
            """,
            (settings.lease_seconds, event_id),
        ).fetchone()


def deliver(event_id: str) -> None:
    event = claim(event_id)
    if event is None:
        return

    error = send(event)
    if error is None:
        save_success(event)
        log.info("event %s: delivered on attempt %d", event_id, event["attempts"])
    elif event["attempts"] >= settings.max_attempts:
        save_failure(event, error, "failed", 0)
        log.info("event %s: gave up after attempt %d: %s", event_id, event["attempts"], error)
    else:
        delay = delay_seconds(event["attempts"])
        save_failure(event, error, "pending", delay)
        log.info(
            "event %s: attempt %d failed, next in %.0fs: %s",
            event_id,
            event["attempts"],
            delay,
            error,
        )


def save_success(event: dict) -> None:
    with connect() as conn:
        conn.execute(
            """
            UPDATE events SET status = 'delivered', delivered_at = now(), last_error = NULL
            WHERE id = %s
            """,
            (event["id"],),
        )


def save_failure(event: dict, error: str, status: str, delay: float) -> None:
    with connect() as conn:
        # Checking attempts means a slow worker can't overwrite a newer attempt's result.
        conn.execute(
            """
            UPDATE events
            SET status = %s, last_error = %s, queued_at = NULL,
                next_attempt_at = now() + make_interval(secs => %s)
            WHERE id = %s AND status = 'pending' AND attempts = %s
            """,
            (status, error, delay, event["id"], event["attempts"]),
        )


def queue_due_events() -> int:
    """Queue every pending event whose time has come. Returns how many.

    This covers retries, and also events that were lost because the API, a worker
    or Redis crashed: Postgres still knows about them.
    """
    with connect() as conn:
        due = conn.execute(
            """
            UPDATE events SET queued_at = now()
            WHERE id IN (
                SELECT id FROM events
                WHERE status = 'pending' AND next_attempt_at <= now()
                  AND (queued_at IS NULL OR queued_at < now() - make_interval(secs => %s))
                ORDER BY next_attempt_at
                LIMIT 100
                FOR UPDATE SKIP LOCKED  -- several workers can do this at once
            )
            RETURNING id
            """,
            (settings.lease_seconds,),
        ).fetchall()
    for event in due:
        queue.push(str(event["id"]))
    return len(due)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    create_tables()
    log.info("waiting for events")
    last_check = 0.0
    while True:
        try:
            if time.monotonic() - last_check >= 1:
                queue_due_events()
                last_check = time.monotonic()
            event_id = queue.pop(wait_seconds=1)
            if event_id:
                deliver(event_id)
        except Exception:
            # Redis or Postgres may be restarting. Keep going: nothing is lost,
            # because unfinished events stay pending in Postgres.
            log.exception("something went wrong, carrying on in 2 seconds")
            time.sleep(2)


if __name__ == "__main__":
    main()
