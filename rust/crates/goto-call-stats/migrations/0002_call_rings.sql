CREATE TABLE call_rings (
    call_id text PRIMARY KEY,
    call_created timestamptz NOT NULL,
    missed jsonb NOT NULL
);

CREATE INDEX call_rings_created ON call_rings (call_created);
