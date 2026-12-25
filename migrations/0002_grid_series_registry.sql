-- 0002_grid_series_registry: local-only GRID series and session status (FR-1, FR-30, FR-41).
-- No event payloads, copied names, or absolute source paths are stored.

CREATE TABLE grid_series_registry (
    title                 TEXT NOT NULL CHECK (title = 'val'),
    series_id             TEXT NOT NULL CHECK (length(series_id) > 0),
    feed_sha256           TEXT CHECK (feed_sha256 IS NULL OR length(feed_sha256) = 64),
    ability_sha256        TEXT CHECK (ability_sha256 IS NULL OR length(ability_sha256) = 64),
    ingest_status         TEXT NOT NULL
        CHECK (ingest_status IN ('DISCOVERED', 'INGESTED', 'EXCLUDED', 'FAILED')),
    series_complete       INTEGER CHECK (series_complete IN (0, 1) OR series_complete IS NULL),
    exclusion_reasons_json TEXT NOT NULL DEFAULT '[]',
    updated_at            TEXT NOT NULL,
    PRIMARY KEY (title, series_id)
);

CREATE TABLE grid_game_sessions (
    title                  TEXT NOT NULL CHECK (title = 'val'),
    series_id              TEXT NOT NULL,
    game_id                TEXT NOT NULL CHECK (length(game_id) > 0),
    session                TEXT NOT NULL CHECK (length(session) > 0),
    session_valid          INTEGER NOT NULL CHECK (session_valid IN (0, 1)),
    finished               INTEGER NOT NULL CHECK (finished IN (0, 1)),
    eligible               INTEGER NOT NULL CHECK (eligible IN (0, 1)),
    exclusion_reasons_json TEXT NOT NULL DEFAULT '[]',
    PRIMARY KEY (title, series_id, game_id, session),
    FOREIGN KEY (title, series_id)
        REFERENCES grid_series_registry (title, series_id),
    CHECK (eligible = (session_valid AND finished))
);

CREATE INDEX grid_game_sessions_eligibility_idx
    ON grid_game_sessions (title, series_id, eligible);