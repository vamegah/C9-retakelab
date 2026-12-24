# Architecture

## Current scope

The Foundation service uses the fixed Python/FastAPI, SQLite, and JSON stack. Domain records, validation, canonical hashing, and audit-chain arithmetic live in `src/core/`; fixture, registry, SQLite, migration, and audit I/O live in `src/adapter/`; configuration, use cases, request tracing, logging, and the HTTP host live in `src/service/`. `src/cli.py` exposes `ingest` and `serve` commands. The Streamlit UI and analytics modules are not implemented.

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

## Data flows and boundaries

- `ingest` reads the configured fixture, parses strict Pydantic records, verifies row relationships and the header checksum, checks for conflicts, stores records and an audit entry in a SQLite transaction, then atomically writes a new registry entry. Identical re-ingest does not append another audit entry.
- At startup, the service applies pending migrations and loads the configured dataset from SQLite only after checking its registry header, schema, row count, synthetic flag, and checksum. Corrupt or mismatched data prevents readiness; the endpoint returns the standard error envelope.
- `GET /readyz` is the only HTTP route. OpenAPI/docs routes are disabled until the API-contract phase. The response describes configuration, migrations, dataset, and the explicitly `not_implemented` model check; it does not provide predictions.
- `RequestIdMiddleware` generates a server-side ID, adds `X-Request-Id`, and supplies the request/dataset context used by JSON logs. Client-provided request IDs are ignored.
- GRID has no network code or field mapping. `GridAdapter` raises `NotConfigured` because the official external contract has not been verified. No credentials or live service calls are part of Foundation.

## Trust and persistence

YAML, environment, CLI, fixture, and registry values are validated at their boundaries. SQL values are bound as parameters. Secrets are accepted only from the environment, represented with `SecretStr`, redacted in structured log fields, and not logged by the application. The default server binds to `127.0.0.1`; authentication and a public deployment boundary are not implemented.

SQLite stores normalized round/buy data, dataset headers, schema migration records, and append-only audit entries. The JSON registry is an additional verified index, not a second database. See [ADR-0001](adr/0001-adapter-boundary.md) and [ADR-0003](adr/0003-storage-choice.md), both accepted for Foundation. ADR-0002 remains proposed; no model choice is implemented.

## Not yet implemented

Analytics, model training/inference/registry, cache, full health/metrics endpoints, API routes beyond `/readyz`, exported cards/provenance, Streamlit, authentication, backup/restore, and the offline package remain pending. The requirement-to-code status is maintained in `implementation-status.md`.
