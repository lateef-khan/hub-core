-- The queues each finished call went through. A row is kept 13 months, as long as GoTo keeps
-- calls; the feature deletes older rows.
CREATE TABLE call_queues (
    call_id text PRIMARY KEY,
    call_created timestamptz NOT NULL,
    queues jsonb NOT NULL
);

CREATE INDEX call_queues_created ON call_queues (call_created);
