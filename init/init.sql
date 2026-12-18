CREATE SCHEMA IF NOT EXISTS stg;

CREATE TABLE IF NOT EXISTS stg.batches (
    batch_id TEXT PRIMARY KEY,
    snapshot_at TIMESTAMPTZ NOT NULL,
    source_sha256 CHAR(64) NOT NULL,
    row_count INTEGER NOT NULL CHECK (row_count > 0),
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE IF NOT EXISTS stg.post_snapshots (
    batch_id TEXT NOT NULL REFERENCES stg.batches(batch_id),
    post_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    business_hash CHAR(32) NOT NULL,
    PRIMARY KEY (batch_id, post_id)
);
