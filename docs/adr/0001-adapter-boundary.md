# ADR-0001: Adapter boundary and verified external data contracts

Status: ACCEPTED — approved for Foundation on 2026-12-23.

## Context

The v1 contract names `list_series(league, season)`, `get_rounds(series_id)`, and `get_economy(series_id)`. V2 adds schema validation, a dataset registry, checksum verification, and fixture-first offline operation. The bundled fixture contains no league or season fields.

## GRID public documentation evidence — reviewed 2026-12-24

- GRID's [Central Data quick-start](https://docs.grid.gg/public/documentation/api-documentation/static-data/data-feed-quick-start-guide) documents GraphQL series metadata, including series ID, title, tournament, and teams. Its Open Access endpoint is `https://api-op.grid.gg/central-data/graphql`.
- GRID's [authentication reference](https://docs.grid.gg/public/documentation/api-reference/getting-started/authentication) documents API-key authentication with the `x-api-key` HTTP header.
- GRID's [Series State documentation](https://docs.grid.gg/public/documentation/api-documentation/in-game-data/series-state) documents the Open Access endpoint `https://api-op.grid.gg/live-data-feed/series-state/graphql`, a nested series/game/segment structure (a segment can be a VALORANT round), and access to a completed series' final state.
- Riot's [announcement dated 2026-11-12](https://lolesports.com/en-PH/news/build-with-official-league-of-legends-esports-data) says Open Access includes Central Data and Series State for LoL and VALORANT Esports; live series data is delayed five minutes. GRID's [Open Access page](https://grid.gg/riot-open-access) describes eligibility, declared intended use, and exclusions.
- GRID's [Cloud9 × JetBrains hackathon terms](https://grid.gg/hackathon-terms-and-conditions) limit access to GRID-selected series and hackathon use, and prohibit exporting or redistributing data. The user confirmed that this project is authorized to persist normalized local records; no permitted VALORANT series ID was available at review time.
- The public docs do not state a GraphQL API version. The user approved recording the version as unpublished as of this review date and capturing a schema fingerprint once authenticated introspection is available.
- The user confirmed on 2026-12-24 that this project has eligible access, normalized local persistence is permitted, and read-only verification is authorized. No permitted VALORANT series ID was available, and no API key was present in the agent process, so no authenticated schema or series response was inspected.

## Decision

- Keep the three source methods behind adapters; normalize records to `SeriesRef`, `RoundRecord`, and `BuyRecord` without GRID field names in the core schema.
- Use the checked-in fixture and registry as the offline default. `FixtureAdapter.list_series` accepts the v1 league/season parameters for compatibility and returns the fixture's sorted series because the fixture has no such fields to filter on.
- Keep `GridAdapter` as a safe, network-free stub. It raises `NotConfigured` regardless of whether a key is present. Implement live access only after authenticated schema evidence and a permitted VALORANT series response establish the exact mapping to the internal records; record the endpoint URLs, access date, schema fingerprint, and any published API version (or that none is published).
- Require a GRID secret through `C9_GRID_API_KEY`; never persist it in YAML, fixtures, logs, or repository files.

## Consequences

Fixture ingest and verified reads are available offline. The public GRID endpoints and authentication method are documented, but exact VALORANT field mapping and series-level access are not verified; the GRID portion of FR-1 remains BLOCKED. Adapter contract, fixture verification, and no-network GRID behavior are covered by `tests/integration/test_adapters.py`.
