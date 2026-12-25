# Operations Runbook

This runbook covers the Foundation implementation only. It does not describe or claim prediction, analytics, authentication, backup automation, or a full deployment procedure.

## Install and configure

From the repository root, use Python 3.11 or newer. Install the pinned runtime set into a virtual environment (`requirements.txt`); use `requirements-dev.txt` only when running tests and quality tools. Do not install dependencies globally for project work.

Configuration precedence is defaults → `config/app.yaml` (or `--config` / `C9_CONFIG_FILE`) → `C9_*` process environment plus the explicit `STL_DATA_DIR` path → CLI flags. Relative paths resolve from the working directory. Unknown keys and invalid values stop startup with a field-level `ConfigError`. `.env.example` documents variable names but is not loaded automatically. Never commit `.env` or put secrets in YAML.

The default configuration binds to `127.0.0.1:8000`, reads `data/fixtures/rounds_sample.json`, uses `data/registry.json`, stores SQLite state at `var/retakelab.db`, and writes logs to `var/log/retakelab.jsonl`. The default log file rotates at 1 MiB and retains five backups. `var/` is ignored by Git.

## Ingest and serve

From the repository root:

```powershell
python -m src.cli ingest --source fixture --dataset-id retakelab-synthetic-v1
python -m src.cli serve
```

The fixture ingest is offline. It validates the schema and checksum, writes the SQLite dataset and audit entry, and registers the header. Repeating identical ingest is a no-op. The fixture and registry JSON are repository files; review changes to them before committing. The SQLite database and logs are local runtime state.

The server applies migrations `0001` and `0002` and verifies the configured fixture dataset before serving. `GET /readyz` is the only route and returns `200` for a verified Foundation dataset. It returns `503` with `C9-DATA-001` when dataset integrity fails. The response reports the model check as `not_implemented`; a ready response is not evidence that predictions or analytics are available. Stop the foreground server with `Ctrl+C`.

## GRID starter source

Keep the official starter repository outside this application repository and set `STL_DATA_DIR` to its root. `ingest --source grid` discovers all rows in `val/series.csv`, streams feed/supplement records, computes compressed-file hashes, records metadata session eligibility/reasons, and writes status plus audit rows to local SQLite. Synthetic all-series ingest tests passed, but the configured sparse checkout contains no compressed feeds, so no real-feed decode or full-corpus ingest is verified. `--dataset-id` is not used for raw GRID series; GRID state is keyed by each `series_id`. No GRID API key is used. Do not copy source feeds, metadata rows, derived datasets, or caches into Git; retain source use and local storage only within the upstream license.

The service has no authentication. Keep the default loopback bind and do not expose it to an untrusted network. The live GRID API is not part of the current source direction. `GridAdapter.list_series` dynamically reads the local index; round reconstruction and economy retrieval remain unimplemented pending later Core work.

## Logs and diagnostics

Logs are JSON lines on stdout and in the rotating file. Each event includes timestamp, level, logger, event, request ID, and dataset ID; secret-looking fields are redacted. API responses include `X-Request-Id`; use it to correlate a request with logs. CLI failures return a stable error code and remediation without a traceback.

Run `python scripts/check_enterprise.py --root .` to verify the Foundation file/configuration contract, exercise migrations in an in-memory database, and re-verify the bundled fixture against its registry. Run `python scripts/generate_synthetic_fixture.py --check` to compare the checked-in fixture with its deterministic generator output.

## Migrations and downgrade

Migrations named `NNNN_lower_snake_case.sql` are applied once, in version order, inside a transaction. Their checksums are recorded in `schema_migrations`; the runner refuses changed applied files and database versions unknown to the running build. Add schema changes as a new numbered migration; never edit an applied migration.

Foundation has no down-migration SQL. To return to an earlier application build, stop the service and use only a verified operator-managed database copy that matches that build's schema. RetakeLab does not currently automate or verify backups/restores; keep copies outside the repository. If no matching verified copy exists, do not roll back or delete the database—restore from a trusted source or roll forward with a new migration. The backup/restore procedure and RPO required by NFR-20 [EXT] are not implemented or set.

## Integrity incidents

If readiness reports `C9-DATA-001`, stop serving the affected dataset. Check the fixture with the generator's `--check` mode and restore a damaged tracked fixture/registry from a trusted repository revision. Ingest does not overwrite corrupted stored rows; there is no automated database repair or backup restore. Preserve the database and logs for investigation rather than deleting them. Do not use synthetic rows as real match data.
