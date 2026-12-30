"""End-to-end tests with a real Postgres, a real Redis and a real receiver."""

import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import psycopg
import pytest
import redis
from fastapi.testclient import TestClient

from courier import queue
from courier.api import app
from courier.db import connect
from courier.signing import verify
from courier.worker import deliver


@pytest.fixture
def api(monkeypatch):
    # A separate queue, so a worker that is already running can't take test events.
    monkeypatch.setattr(queue, "QUEUE", "courier:test")
    try:
        with connect():
            pass
        queue.client.delete(queue.QUEUE)
    except (psycopg.OperationalError, redis.ConnectionError):
        if os.getenv("CI"):
            raise
        pytest.skip("needs the database and Redis: docker compose up -d db redis")
    with TestClient(app) as client:
        yield client
    queue.client.delete(queue.QUEUE)


@pytest.fixture
def receiver():
    """A small web server that remembers what it gets and answers `reply_with`."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            self.server.received.append((dict(self.headers), body))
            self.send_response(self.server.reply_with)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.received, server.reply_with = [], 200
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def make_endpoint(api, receiver):
    url = f"http://127.0.0.1:{receiver.server_port}/hook"
    return api.post("/endpoints", json={"url": url}).json()


def post_event(api, endpoint, payload, key="order-1"):
    return api.post(
        "/events",
        json={"endpoint_id": endpoint["id"], "idempotency_key": key, "payload": payload},
    )


def test_event_is_delivered_and_signed(api, receiver):
    endpoint = make_endpoint(api, receiver)
    created = post_event(api, endpoint, {"amount": 10})
    assert created.status_code == 202

    deliver(queue.pop())

    headers, body = receiver.received[0]
    timestamp = int(headers["Webhook-Timestamp"])
    assert verify(endpoint["secret"], timestamp, body, headers["Webhook-Signature"])
    event = api.get(f"/events/{created.json()['id']}").json()
    assert (event["status"], event["attempts"]) == ("delivered", 1)


def test_same_event_twice_is_queued_once(api, receiver):
    endpoint = make_endpoint(api, receiver)
    first = post_event(api, endpoint, {"amount": 10})
    second = post_event(api, endpoint, {"amount": 10})

    assert second.status_code == 200
    assert second.json()["duplicate"] is True
    assert second.json()["id"] == first.json()["id"]
    assert queue.client.llen(queue.QUEUE) == 1


def test_same_key_with_other_payload_is_refused(api, receiver):
    endpoint = make_endpoint(api, receiver)
    post_event(api, endpoint, {"amount": 10})
    assert post_event(api, endpoint, {"amount": 99}).status_code == 409


def test_receiver_error_is_recorded(api, receiver):
    receiver.reply_with = 500
    endpoint = make_endpoint(api, receiver)
    event_id = post_event(api, endpoint, {"amount": 10}).json()["id"]

    deliver(queue.pop())

    event = api.get(f"/events/{event_id}").json()
    assert event["status"] == "failed"
    assert event["last_error"] == "Receiver answered 500"


def test_unknown_endpoint_is_refused(api):
    missing = {"id": "00000000-0000-0000-0000-000000000000"}
    assert post_event(api, missing, {}).status_code == 404
