-- 0001_init: Foundation schema (NFR-7, FR-4, NFR-19).
-- Applied in one transaction by src/adapter/migrations.py, which also records
-- the version in schema_migrations. Do not edit after release; add 0002_*.sql.

CREATE TABLE schema_migrations (
    version    TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    sha256     TEXT NOT NULL,
    applied_at TEXT NOT NULL
);

CREATE TABLE dataset_registry (
    dataset_id     TEXT PRIMARY KEY,
    schema_version TEXT NOT NULL,
    sha256         TEXT NOT NULL CHECK (length(sha256) = 64),
    row_count      INTEGER NOT NULL CHECK (row_count >= 0),
    synthetic      INTEGER NOT NULL CHECK (synthetic IN (0, 1)),
    created_at     TEXT NOT NULL,
    source         TEXT NOT NULL
);

CREATE TABLE rounds (
    dataset_id               TEXT NOT NULL REFERENCES dataset_registry (dataset_id),
    round_id                 TEXT NOT NULL,
    series_id                TEXT NOT NULL,
    round_number             INTEGER NOT NULL CHECK (round_number >= 1),
    opponent_id              TEXT NOT NULL,
    map                      TEXT NOT NULL,
    site                     TEXT NOT NULL CHECK (site IN ('A', 'B', 'C')),
    spike_planted            INTEGER NOT NULL CHECK (spike_planted IN (0, 1)),
    plant_time_sec           REAL NOT NULL CHECK (plant_time_sec >= 0),
    round_time_sec           REAL NOT NULL CHECK (round_time_sec >= 0),
    attackers_alive_at_plant INTEGER NOT NULL CHECK (attackers_alive_at_plant BETWEEN 1 AND 5),
    defenders_alive_at_plant INTEGER NOT NULL CHECK (defenders_alive_at_plant BETWEEN 1 AND 5),
    defuse_kits              INTEGER NOT NULL
        CHECK (defuse_kits BETWEEN 0 AND defenders_alive_at_plant),
    utility_smoke            INTEGER NOT NULL CHECK (utility_smoke BETWEEN 0 AND 2),
    utility_flash            INTEGER NOT NULL CHECK (utility_flash BETWEEN 0 AND 4),
    utility_recon            INTEGER NOT NULL CHECK (utility_recon BETWEEN 0 AND 2),
    utility_molly            INTEGER NOT NULL CHECK (utility_molly BETWEEN 0 AND 2),
    ultimates_available      INTEGER NOT NULL CHECK (ultimates_available >= 0),
    plant_cluster            INTEGER CHECK (plant_cluster IS NULL OR plant_cluster >= 0),
    plant_x                  REAL,
    plant_y                  REAL,
    retake_won               INTEGER NOT NULL CHECK (retake_won IN (0, 1)),
    synthetic                INTEGER NOT NULL CHECK (synthetic IN (0, 1)),
    PRIMARY KEY (dataset_id, round_id),
    UNIQUE (dataset_id, series_id, round_number),
    CHECK ((plant_x IS NULL) = (plant_y IS NULL))
);

CREATE TABLE buy_records (
    dataset_id        TEXT NOT NULL,
    round_id          TEXT NOT NULL,
    credits_spent     INTEGER NOT NULL CHECK (credits_spent >= 0),
    credits_remaining INTEGER NOT NULL CHECK (credits_remaining >= 0),
    bought_smoke      INTEGER NOT NULL CHECK (bought_smoke BETWEEN 0 AND 2),
    bought_flash      INTEGER NOT NULL CHECK (bought_flash BETWEEN 0 AND 4),
    bought_recon      INTEGER NOT NULL CHECK (bought_recon BETWEEN 0 AND 2),
    bought_molly      INTEGER NOT NULL CHECK (bought_molly BETWEEN 0 AND 2),
    PRIMARY KEY (dataset_id, round_id),
    FOREIGN KEY (dataset_id, round_id) REFERENCES rounds (dataset_id, round_id)
);

CREATE TABLE audit_log (
    seq          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts           TEXT NOT NULL,
    actor        TEXT NOT NULL,
    action       TEXT NOT NULL,
    target       TEXT NOT NULL,
    dataset_id   TEXT,
    model_sha256 TEXT,
    outcome      TEXT NOT NULL,
    prev_hash    TEXT NOT NULL CHECK (length(prev_hash) = 64),
    hash         TEXT NOT NULL UNIQUE CHECK (length(hash) = 64)
);

CREATE TRIGGER audit_log_no_update
BEFORE UPDATE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is append-only');
END;

CREATE TRIGGER audit_log_no_delete
BEFORE DELETE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is append-only');
END;
