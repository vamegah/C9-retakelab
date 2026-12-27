# ADR-0001: Adapter boundary and GRID starter dataset

Status: ACCEPTED — Foundation adapter boundary approved 2026-12-23; VALORANT-wide local dataset source approved 2026-12-24. FR-35–37 mappings are limited to the source-verified metric fields documented in `docs/provenance.md`; normalized retake/economy domain mappings remain unimplemented.

## Context

The v1 contract names `list_series(league, season)`, `get_rounds(series_id)`, and `get_economy(series_id)`. V2 adds schema validation, a dataset registry, checksum verification, and fixture-first offline operation. The approved product update expands the data source to all permitted VALORANT series in the official hackathon starter repository, rather than a Cloud9-only selection.

## Prior live API research — not the active source direction

- GRID's [Central Data quick-start](https://docs.grid.gg/public/documentation/api-documentation/static-data/data-feed-quick-start-guide) documents GraphQL series metadata, including series ID, title, tournament, and teams. Its Open Access endpoint is `https://api-op.grid.gg/central-data/graphql`.
- GRID's [authentication reference](https://docs.grid.gg/public/documentation/api-reference/getting-started/authentication) documents API-key authentication with the `x-api-key` HTTP header.
- GRID's [Series State documentation](https://docs.grid.gg/public/documentation/api-documentation/in-game-data/series-state) documents the Open Access endpoint `https://api-op.grid.gg/live-data-feed/series-state/graphql`, a nested series/game/segment structure (a segment can be a VALORANT round), and access to a completed series' final state.
- Riot's [announcement dated 2026-11-12](https://lolesports.com/en-PH/news/build-with-official-league-of-legends-esports-data) says Open Access includes Central Data and Series State for LoL and VALORANT Esports; live series data is delayed five minutes. GRID's [Open Access page](https://grid.gg/riot-open-access) describes eligibility, declared intended use, and exclusions.
- GRID's [Cloud9 × JetBrains hackathon terms](https://grid.gg/hackathon-terms-and-conditions) limit access to GRID-selected series and hackathon use, and prohibit exporting or redistributing data. The user confirmed that this project is authorized to persist normalized local records; no permitted VALORANT series ID was available at review time.
- The public docs do not state a GraphQL API version. The user approved recording the version as unpublished as of this review date and capturing a schema fingerprint once authenticated introspection is available.
- The user confirmed on 2026-12-24 that this project has eligible access, normalized local persistence is permitted, and read-only verification is authorized. No permitted VALORANT series ID was available, and no API key was present in the agent process, so no authenticated schema or series response was inspected.

## Active dataset-source evidence — reviewed 2026-12-24, updated 2026-12-26

- The [official starter repository at commit `af2355877299e99b27e247951415e6fb5a40fc82`](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter/tree/af2355877299e99b27e247951415e6fb5a40fc82) documents `val/series.csv`, per-series `val/events_{seriesId}_grid.jsonl.zst` feeds, optional `val-ability-supplements/{seriesId}.jsonl.zst`, and `meta/*.csv` tables in its [README](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter/blob/af2355877299e99b27e247951415e6fb5a40fc82/README.md).
- The repository's [agent data-contract instructions](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter/blob/af2355877299e99b27e247951415e6fb5a40fc82/AGENTS.md) describe UTF-8 JSON Lines in zstd frames, per-session sequence resets at `grid-started-feed`, partial `seriesState` updates, explicit reversal events, and `meta/games.csv` `session_valid`. They recommend streaming and warn that the full uncompressed VALORANT corpus is about 160 GB.
- The [README metadata reference](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter/blob/af2355877299e99b27e247951415e6fb5a40fc82/README.md#metadata-teams-players-tournaments) documents six tables: tournaments, teams, players, characters, games, and rosters. Every table has `title` (`val` or `lol`); IDs are unique only within a title. The games table documents map, patch, teams/sides/scores, `finished`, `session`, and `session_valid`; rosters documents player/agent identities and `session`. The series index documents `series_id`, `event`, `stage`, `scheduled_start`, `teams`, `file`, and optional `ability_supplement`.
- The README's initial inventory expectations of 857 VALORANT series and 2,081 games were verified against the complete configured index and metadata; neither count is a hardcoded limit.
- The repository's [license](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter/blob/af2355877299e99b27e247951415e6fb5a40fc82/LICENSE.md) describes the data as proprietary and limited to hackathon use, with redistribution prohibited. Access and retention remain subject to that license; source feeds, copied metadata, derived data, and caches must not enter this application's Git history.
- Historical sparse-source finding (2026-12-24): the initial configured path had the complete index and metadata but no event feeds, and its Git origin/revision was not inspected. The current external checkout's `HEAD` was verified on 2026-12-26 at `af2355877299e99b27e247951415e6fb5a40fc82`; it contains all 857 indexed event feeds and 856 declared ability supplements. The all-series raw ingest and unchanged-source repeat were verified separately; no source files or derived rows were copied into this application repository.
- Bounded FR-35–37 source validation dynamically selected one metadata-eligible series with a supplement, streamed its feed/supplement, and verified map/team/player fields, ability event-ID joins, and matching round IDs. This is not an all-series competitive-metric run.

## Decision

- Keep source-specific fields in `src/adapter/`; normalize only verified data into domain records and preserve GRID IDs as stable identifiers.
- For this product scope, `GridAdapter` reads the external starter repository through `STL_DATA_DIR`; it does not call the live GraphQL API and does not require `C9_GRID_API_KEY`. `val/series.csv` is the authoritative dynamic series index.
- Keep `data/registry.json` limited to code-owned fixture entries. Store GRID-derived registry state, indexes, data, and caches only under ignored local runtime storage; do not copy source-repository files into this repository.
- Stream feeds and optional supplements by series/session. Use source metadata and event IDs for joins and filters; unsupported or unverified fields remain unavailable rather than being inferred.
- The old live-API research above remains historical only. Any future live GRID API integration requires a separate explicit scope decision and verified external contract.

## Consequences

Fixture ingest and verified reads are implemented offline. FR-28–31 discovery, metadata, eligibility, bounded streaming, raw per-series hash/status storage, audit, and the all-series CLI path are verified. FR-35–37 source-supported per-series metric projections are bounded-source tested but have not been run across all indexed series; metric aggregates are not persisted and no API/UI integration is claimed. `GridAdapter.list_series` is dynamic; normalized retake/economy methods remain unimplemented.
