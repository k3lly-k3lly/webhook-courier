-- An endpoint is a receiver: a URL that wants to hear about events.
CREATE TABLE IF NOT EXISTS endpoints (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    url        text NOT NULL,
    secret     text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- An event is one message for one endpoint.
CREATE TABLE IF NOT EXISTS events (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    endpoint_id     uuid NOT NULL REFERENCES endpoints (id),
    idempotency_key text NOT NULL,
    payload         jsonb NOT NULL,
    status          text NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'delivered', 'failed')),
    attempts        integer NOT NULL DEFAULT 0,
    last_error      text,
    created_at      timestamptz NOT NULL DEFAULT now(),
    delivered_at    timestamptz,
    -- The database itself refuses to store the same event twice.
    UNIQUE (endpoint_id, idempotency_key)
);

-- Week 2: retries. "IF NOT EXISTS" lets this run safely on a database from week 1.
-- next_attempt_at: the event must not be sent before this time.
-- queued_at: when its id was last put in Redis (empty means it is not queued).
ALTER TABLE events ADD COLUMN IF NOT EXISTS next_attempt_at timestamptz NOT NULL DEFAULT now();
ALTER TABLE events ADD COLUMN IF NOT EXISTS queued_at timestamptz;

-- Makes "which pending events are due?" fast, however many events are finished.
CREATE INDEX IF NOT EXISTS events_due ON events (next_attempt_at) WHERE status = 'pending';
