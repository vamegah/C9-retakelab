# ADR-0001: Adapter boundary and verified external data contracts

Status: ACCEPTED — approved for Foundation on 2026-12-23.

## Context

The v1 contract names `list_series(league, season)`, `get_rounds(series_id)`, and `get_economy(series_id)`. V2 adds schema validation, a dataset registry, checksum verification, and fixture-first offline operation. The bundled fixture contains no league or season fields. GRID endpoint URLs, fields, authentication, API version, and permissions have not been verified against official documentation.

## Decision

- Keep the three source methods behind adapters; normalize records to `SeriesRef`, `RoundRecord`, and `BuyRecord` without GRID field names in the core schema.
- Use the checked-in fixture and registry as the offline default. `FixtureAdapter.list_series` accepts the v1 league/season parameters for compatibility and returns the fixture's sorted series because the fixture has no such fields to filter on.
- Keep `GridAdapter` as a safe, network-free stub. It raises `NotConfigured` regardless of whether a key is present. Implement live access only after official GRID documentation has been recorded here with URL, access date, version, exact contract evidence, and approved credentials.
- Require a GRID secret through `C9_GRID_API_KEY`; never persist it in YAML, fixtures, logs, or repository files.

## Consequences

Fixture ingest and verified reads are available offline. GRID selection/ingest remains unavailable and the GRID portion of FR-1 is BLOCKED until its contract is verified; no endpoint, field, or auth flow is inferred. Adapter contract, fixture verification, and no-network GRID behavior are covered by `tests/integration/test_adapters.py`.
