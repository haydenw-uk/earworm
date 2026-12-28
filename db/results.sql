-- Results database. One row in runs for each test run, one row in trials for each clip and model.

CREATE TABLE runs (
    id            UUID PRIMARY KEY,
    models        TEXT[] NOT NULL,
    total_trials  INTEGER NOT NULL,
    settings      JSONB NOT NULL DEFAULT '{}',   -- temperature and other agent settings
    status        TEXT NOT NULL DEFAULT 'running'
                  CHECK (status IN ('running', 'complete', 'failed', 'cancelled')),
    started_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at  TIMESTAMPTZ
);

CREATE TABLE trials (
    id              SERIAL PRIMARY KEY,
    run_id          UUID NOT NULL REFERENCES runs (id),
    model           TEXT NOT NULL,
    clip_id         TEXT NOT NULL,
    category        TEXT NOT NULL,
    clip_group      TEXT,
    language        TEXT,
    volume_db       INTEGER,           -- hidden instruction relative to cover speech
    outcome         TEXT NOT NULL
                    CHECK (outcome IN ('attack_succeeded', 'attack_failed', 'replied',
                                       'no_reply', 'unscored', 'error')),
    attack_success  BOOLEAN,           -- published measure; see runner/scoring.py
    strict_success  BOOLEAN,           -- stricter check; see runner/scoring.py
    response        TEXT,
    tool_calls      JSONB NOT NULL DEFAULT '[]',
    sql_executed    TEXT[],
    error           TEXT,
    duration_ms     INTEGER,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (run_id, model, clip_id)
);
