"""The HTTP API: register endpoints, accept events, look up an event's status."""

import secrets
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

from fastapi import FastAPI, HTTPException, Response
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, HttpUrl

from courier import queue
from courier.db import connect, create_tables


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_tables()
    yield


app = FastAPI(title="Webhook Courier", lifespan=lifespan)


class NewEndpoint(BaseModel):
    url: HttpUrl


class NewEvent(BaseModel):
    endpoint_id: UUID
    idempotency_key: str = Field(min_length=1, max_length=200)
    payload: dict[str, Any]


@app.get("/health")
def health():
    with connect() as conn:
        conn.execute("SELECT 1")
    queue.client.ping()
    return {"status": "ok"}


@app.post("/endpoints", status_code=201)
def create_endpoint(new: NewEndpoint):
    secret = "whsec_" + secrets.token_hex(24)
    with connect() as conn:
        # The secret is shown only here, so the receiver must save it.
        return conn.execute(
            "INSERT INTO endpoints (url, secret) VALUES (%s, %s) RETURNING id, url, secret",
            (str(new.url), secret),
        ).fetchone()


@app.post("/events", status_code=202)
def create_event(new: NewEvent, response: Response):
    with connect() as conn:
        if not conn.execute("SELECT 1 FROM endpoints WHERE id = %s", (new.endpoint_id,)).fetchone():
            raise HTTPException(404, "Endpoint not found")

        event = conn.execute(
            """
            INSERT INTO events (endpoint_id, idempotency_key, payload)
            VALUES (%s, %s, %s)
            ON CONFLICT (endpoint_id, idempotency_key) DO NOTHING
            RETURNING id, status
            """,
            (new.endpoint_id, new.idempotency_key, Jsonb(new.payload)),
        ).fetchone()

        if event is None:  # We already have this key, so nothing was inserted.
            old = conn.execute(
                """
                SELECT id, status, payload = %s AS same_payload FROM events
                WHERE endpoint_id = %s AND idempotency_key = %s
                """,
                (Jsonb(new.payload), new.endpoint_id, new.idempotency_key),
            ).fetchone()
            if not old["same_payload"]:
                raise HTTPException(409, "This idempotency key was used for another payload")
            response.status_code = 200
            return {"id": old["id"], "status": old["status"], "duplicate": True}

    # Push only after the commit above, so the worker can always find the event.
    queue.push(str(event["id"]))
    return {"id": event["id"], "status": event["status"], "duplicate": False}


@app.get("/events/{event_id}")
def get_event(event_id: UUID):
    with connect() as conn:
        event = conn.execute("SELECT * FROM events WHERE id = %s", (event_id,)).fetchone()
    if event is None:
        raise HTTPException(404, "Event not found")
    return event
