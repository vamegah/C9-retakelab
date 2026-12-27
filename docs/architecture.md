# Architecture

## Current scope

The implemented Foundation uses Python/FastAPI, SQLite, and JSON. Domain records, validation, canonical hashing, audit-chain arithmetic, and FR-30 eligibility utilities live in `src/core/`; fixture, registry, SQLite, migration, and audit I/O live in `src/adapter/`; configuration, use cases, request tracing, logging, and the HTTP host live in `src/service/`. `src/cli.py` exposes `ingest` and `serve`. FR-28–31 discovery, metadata, eligibility, bounded streaming, and all-series GRID ingestion are implemented. FR-34 core filtering, source projection, and its approved filter API route are implemented; analytics, coaching, and UI controls are not.

### Implemented Foundation flow (fixture only)

```mermaid
flowchart LR
    F[Fixture JSON] --> V[Validated core records]
    V --> H[Canonical dataset SHA-256]
    H --> I[Ingest use case]
    I --> D[(SQLite: rounds, buys, registry, audit)]
    I --> R[JSON dataset registry]
    S[FastAPI GET /readyz] --> Q[Readiness use case]
    Q --> M[Apply versioned migrations]
    Q --> L[Load DB records and verify registry + checksum]
    L --> S
```

### Target VALORANT-wide flow (partially implemented)

```mermaid
flowchart LR
    R[External GRID repository<br/>STL_DATA_DIR] --> I[series.csv discovery + metadata]
    I --> E[Eligibility + completeness]
    E --> G[Streaming feed + supplement ingestion]
    G --> S[Per-session event reconstruction]
    S --> F[Validated features + provenance]
    F --> A[Supported analytics + model registry]
    A --> C[Benchmarks + coaching evidence]
    C --> API[FastAPI contracts]
    API --> UI[Competition-wide UI]
    G --> L[(Ignored local runtime storage)]
```

The full uncompressed dataset must never be loaded into memory or copied into this repository. All source-derived registry state and caches remain local-only.

For FR-34, `src/adapter/segments.py` projects `series.csv` and metadata into source-backed context rows, and `POST /segments/filter` applies the pure filter contract. It does not read or reconstruct event feeds, calculate analytics, or provide general FR-40 browsing. The Streamlit filter UI remains blocked by CVE-2026-137940; see [the dependency security assessment](security/CVE-2026-137940.md). The planned filter-only UI does not need image uploads or image processing.

## Data flows and boundaries

- `ingest` reads the configured fixture, parses strict Pydantic records, verifies row relationships and the header checksum, checks for conflicts, stores records and an audit entry in a SQLite transaction, then atomically writes a new registry entry. Identical re-ingest does not append another audit entry.
- At startup, the service applies pending migrations and loads the configured dataset from SQLite only after checking its registry header, schema, row count, synthetic flag, and checksum. Corrupt or mismatched data prevents readiness; the endpoint returns the standard error envelope.
- `GET /readyz` and the approved FR-34 `POST /segments/filter` are the current HTTP routes. OpenAPI/docs routes remain disabled until FR-14. Readiness describes configuration, migrations, dataset, and the explicitly `not_implemented` model check; it does not provide predictions.
- `RequestIdMiddleware` generates a server-side ID, adds `X-Request-Id`, and supplies the request/dataset context used by JSON logs. Client-provided request IDs are ignored.
- `src/adapter/series_index.py` reads every row from `val/series.csv` under `STL_DATA_DIR` and confines feed/supplement paths. `src/adapter/metadata.py` loads the six metadata tables; `src/core/eligibility.py` classifies session validity/completeness. `src/service/grid_ingest.py` wires hashes, bounded streaming, eligibility, local registry state, and audit updates into `ingest --source grid`; full ingestion and an unchanged-source repeat were verified against the pinned complete checkout. `src/adapter/segments.py` separately maps source index/metadata to FR-34 context records. `GridAdapter` round/economy normalized methods remain unimplemented pending later phases.

## Trust and persistence

YAML, environment, CLI, fixture, and registry values are validated at their boundaries. `STL_DATA_DIR` is a nonsecret path validated and confined to its configured root. SQL values are bound as parameters. Any future secrets must be accepted only from the environment, represented with `SecretStr`, redacted in structured log fields, and never logged. The default server binds to `127.0.0.1`; authentication and a public deployment boundary are not implemented.

SQLite stores normalized round/buy data, dataset headers, schema migration records, append-only audit entries, and the local-only `grid_series_registry`/`grid_game_sessions` tables. `GridRegistryStore` writes changed status and session snapshots with audit entries in the caller's transaction and is wired to all-series CLI ingestion. The JSON registry remains a verified index for code-owned fixtures, not a second database. See [ADR-0001](adr/0001-adapter-boundary.md) and [ADR-0003](adr/0003-storage-choice.md), both accepted for Foundation. ADR-0002 remains proposed; no model choice is implemented.

## Not yet implemented

Feature engineering and metrics, benchmarks, coaching recommendations, model training/inference/registry, cache, full health/metrics endpoints, API routes beyond `/readyz` and the FR-34 filter endpoint, exported cards/provenance, Streamlit, authentication, backup/restore, and the offline package remain pending. The requirement-to-code status is maintained in `implementation-status.md`.
