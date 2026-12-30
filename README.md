# Webhook Courier

A self-hostable service that delivers webhooks. An app hands it an event, and the
service sends that event to the receiver's URL with a signature.

**Status: week 2.** Events are accepted, stored, signed and delivered at least once, with
retries and crash recovery.

## How it works

```
your app --POST /events--> API --> Postgres (stores the event)
                            |
                            +----> Redis (queue of event ids) --> worker --> receiver
```

1. The API saves the event in Postgres, then puts its id in Redis and answers right away.
2. The worker takes the id, loads the event, signs it and sends it.
3. The result is saved, and `GET /events/{id}` shows it.
4. If delivery fails, the worker tries again after about 10s, 20s, 40s and so on, up to 10
   attempts. After that the event is `failed`, and `POST /events/{id}/retry` restarts it.

## Design decisions

- **At least once, not exactly once.** If a receiver gets a webhook but its reply is lost, the
  only safe choice is to send it again. Every attempt has the same `Webhook-Id`, so receivers
  can ignore repeats.
- **Postgres is the truth, Redis is only a fast to-do list.** Every second the worker looks in
  Postgres for pending events that are due. If Redis loses its data or a worker crashes, the
  events are picked up again after about a minute.
- **No ordering guarantee.** An event waiting for a retry does not hold up newer ones.

## Run it

```bash
docker compose up --build
```

Then open http://localhost:8001/docs.

## Test it

```bash
docker compose up -d db redis
uv sync
uv run pytest -v
```

## Known gaps

- One worker sends one webhook at a time, so a slow receiver delays the others.
- The API has no login, and it will call any URL, including private ones. Run it only on
  your own machine for now.

## Acknowledgment

Built with help from Claude (Anthropic), which wrote much of the code.
