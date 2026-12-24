# ADR-0003: SQLite and JSON artifact storage choice

Status: ACCEPTED — approved for Foundation on 2026-12-23.

## Context

The fixed v2 stack specifies SQLite plus JSON artifacts. Foundation needs a local dataset registry, validated round/buy storage, migration history, and an append-only audit log without requiring a live service or second datastore. The approved v2 schema extends the preserved v1 round shape with `series_id`, `round_number`, `opponent_id`, `plant_x`, and `plant_y`; `BuyRecord` is linked by `round_id`.

## Decision

- Store normalized `rounds`, `buy_records`, `dataset_registry`, `audit_log`, and `schema_migrations` in SQLite under the configured `database_path` (default `var/retakelab.db`). Keep the validated source fixture and dataset registry as JSON files.
- Use parameterized SQL in the adapter boundary. Apply versioned SQL migrations transactionally and record each file checksum; never rewrite an applied migration.
- Compute dataset SHA-256 from canonical JSON of validated `RoundRecord` and `BuyRecord` values, sorted by `round_id`, excluding the header. This avoids a self-referential header checksum and makes the value independent of JSON formatting and line endings.
- Keep domain validation and hash-chain arithmetic pure in `src/core/`; adapters own filesystem and SQLite I/O.

## Consequences

The app runs offline using SQLite and JSON only; there is no second datastore. Dataset storage, registry verification, idempotent migration, and append-only hash-chained audit behavior are covered by unit and integration tests. No down-migration is supplied; the limited manual downgrade policy is documented in `docs/operations.md`. Automated backup/restore is not implemented (NFR-20 [EXT]).
