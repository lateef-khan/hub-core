CREATE TABLE call_queues (
    call_id text PRIMARY KEY,
    call_created timestamptz NOT NULL,
    queues jsonb NOT NULL
);

CREATE INDEX call_queues_created ON call_queues (call_created);
