# Webhook Courier

A self-hostable service that delivers webhooks. An app hands it an event, and the
service sends that event to the receiver's URL with a signature.

**Status: week 1.** Events are accepted, stored, signed and sent once. Retries come next.

## How it works

```
your app --POST /events--> API --> Postgres (stores the event)
                            |
                            +----> Redis (queue of event ids) --> worker --> receiver
```

1. The API saves the event in Postgres, then puts its id in Redis and answers right away.
2. The worker takes the id, loads the event, signs it and sends it.
3. The result is saved, and `GET /events/{id}` shows it.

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

- A failed delivery is not retried yet.
- If the API or worker crashes at the wrong moment, an event can stay `pending` in Postgres.
- The API has no login, and it will call any URL, including private ones. Run it only on
  your own machine for now.

## Acknowledgment

Built with help from Claude (Anthropic), which wrote much of the code.
