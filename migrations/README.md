Apply numbered, idempotent SQL migrations through `src/adapter/migrations.py`; applied versions and checksums are recorded in `schema_migrations`.

- `0001_init.sql` creates the fixture Foundation tables.
- `0002_grid_series_registry.sql` adds the local-only `grid_series_registry` and `grid_game_sessions` tables. It stores stable IDs, source hashes, processing/completeness flags, and exclusion-reason arrays; it does not store raw event payloads, names, or absolute paths.

`grid_series_registry.ingest_status` describes event-feed availability/processing. `grid_game_sessions.eligible` is derived only from source `session_valid` and `finished` flags; an event-feed exclusion does not invalidate metadata-supported game results.

GRID registry writes and their existing audit-log entries share a transaction and are wired to the all-series ingest CLI. The configured sparse source contains no compressed feeds, so a real event run remains unverified. There is no automatic downgrade; follow the verified-copy/recovery policy in `docs/operations.md`.
