---
sessionId: session-261223-155953-ahmd
---

# Scope and evidence

### Discovery outcome

- Authority: `docs/requirements/00-shared-contract.md` → `docs/requirements/project-v2.md` → non-conflicting `docs/requirements/project-v1-baseline.md`; `AGENTS.md` and `.junie/guidelines.md` impose additional execution controls. V1 and v2 reuse FR numbers for different requirements; never treat an ID as interchangeable across versions.
- `README.md` and `docs/implementation-status.md` identify an unimplemented v2 scaffold. `src/` contains only four layer README files; `tests/` contains only README files. No runtime implementation, executable tests, fixture dataset, model, dataset registry, or SQL migration was found. All three ADRs are **PROPOSED**, not accepted.
- `data/parameters.json`, `config/app.yaml`, `.env.example`, `Dockerfile`, `docker-compose.yml`, `Makefile`, and both checker scripts are placeholders or partial scaffolding. CI only invokes the partial structural checker. `requirements.txt` contains no pinned packages; `DEPENDENCIES.md` contains no approved versions or scans.
- No application files were changed, dependencies installed, live services contacted, credentials created, or tests executed. No pass or compliance claim is made.

### Traceability convention

The inventory tabs cover every v2 `NFR-1`–`NFR-24` and `FR-1`–`FR-27` individually, including tier and acceptance intent. Paths in those tabs are **proposed future implementation/test locations**, not existing files or approved cross-component design; existing documents and scaffold paths are named as evidence. Proposed `src/core`, `src/adapter`, `src/service`, and `src/ui` locations follow the existing layer READMEs. All proposed tests are currently absent. Where several requirements share a test file, each row identifies the cases that file must eventually cover.

### Scope limits

No draft tools, placement heatmaps, live tracking, video/CV, player ratings, full-round probability, generic scouting UI, deep learning, runtime training, external IdP, or second datastore. No invented GRID contract, endpoints, data, metrics, or implementation status. CORE comes first; do not partially build EXT.

# NFR inventory

### Shared contract — individual traceability

Every file below is proposed unless it is an existing scaffold/document. Test paths name planned tests, not executed tests.

| ID / tier | Requirement and acceptance | Implementation / evidence → tests |
|---|---|---|
| NFR-1 [CORE] | Validated layered config: defaults → YAML → `C9_*` env → CLI; field-level startup errors. | `src/service/config.py`, `config/app.yaml` → `tests/unit/test_config.py` precedence and invalid fields. |
| NFR-2 [CORE] | Secrets absent from Git, documented env keys, required-secret checks, gitleaks in CI. | `.env.example`, `src/service/config.py`, `.github/workflows/ci.yml` → `tests/unit/test_config.py`; scanner gate. |
| NFR-3 [CORE] | JSON stdout and rotating-file logs with `ts`, `level`, `logger`, `event`, `request_id`, `dataset_id`; configurable level; no PII. | `src/service/logging.py` → `tests/unit/test_logging.py`. |
| NFR-4 [CORE] | Liveness, config/dataset/model readiness, Prometheus requests/latency/cache/insufficient-data metrics. | `src/service/health.py`, `src/service/metrics.py` → `tests/integration/test_health.py`. |
| NFR-5 [CORE] | Five typed errors, stable `C9-<DOMAIN>-<NNN>` codes, HTTP status mapping and four-field error envelope. | `src/core/errors.py`, `src/service/errors.py` → `tests/unit/test_errors.py`, `tests/integration/test_errors.py`. First slice covers taxonomy only. |
| NFR-6 [CORE] | Dataset `dataset_id`, `schema_version`, `sha256`, `row_count`, `synthetic`, `created_at`; verify schema/checksum and refuse corruption. | `src/adapter/datasets.py`, `data/registry.json` → `tests/unit/test_datasets.py`, `tests/integration/test_foundation.py`. |
| NFR-7 [CORE] | Versioned, idempotent startup migrations with `schema_migrations`; document downgrade. | `migrations/0001_init.sql`, `src/adapter/migrations.py`, `docs/operations.md` → `tests/integration/test_migrations.py`. |
| NFR-8 [CORE] | Fixture-scale p95 cached reads <300 ms, cold compute <2 s, memory <1 GB, asserted. | `src/service/cache.py`, `tests/load/locustfile.py` → `tests/load/test_budgets.py`. |
| NFR-9 [CORE] | Pure computations from specified inputs/artifacts/checksum; record seeds; 100× hash comparisons. | `src/core/`, `data/parameters.json` → `tests/property/test_determinism.py`. |
| NFR-10 [CORE] | Boundary validation; parameterized SQL; no eval/dynamic SQL; path guards; bandit and dependency audit in CI. | `src/adapter/`, `src/service/`, `.github/workflows/ci.yml` → `tests/unit/test_security.py`, `tests/integration/test_security.py`; scanner gates. |
| NFR-11 [CORE] | WCAG 2.1 AA, keyboard/focus, ≥4.5:1 contrast, semantic labels, no color-only encoding; checklist/screenshots. | `src/ui/app.py`, `docs/a11y.md` → `tests/integration/test_ui_accessibility.py`; documented keyboard/visual evidence. |
| NFR-12 [EXT] | All user-visible strings in `locales/en.json`, accessed by lookup. | `src/ui/i18n.py`, `locales/en.json` → `tests/unit/test_i18n.py`. |
| NFR-13 [CORE] | Multi-stage non-root digest-pinned Docker, compose, wheel, self-contained network-disabled offline bundle. | `Dockerfile`, `docker-compose.yml`, `Makefile`, `src/cli.py` → `tests/integration/test_offline_bundle.py`; package/offline-smoke gates. |
| NFR-14 [CORE] | Every export embeds six-field provenance and re-derives byte-identically. | `src/core/provenance.py`, `src/adapter/artifacts.py`, `scripts/check_provenance.py` → `tests/golden/test_artifacts.py`, `tests/contract/test_provenance.py`. |
| NFR-15 [CORE] | Offline unit/integration/contract/golden/property pyramid; ≥80% `src/core` line coverage enforced in CI. | `tests/{unit,integration,contract,golden,property}/`, `.github/workflows/ci.yml` → corresponding suites and coverage gate. |
| NFR-16 [CORE] | Ruff lint/format and `mypy --strict src/core src/service`, enforced in CI. | `Makefile`, `.github/workflows/ci.yml` → lint, formatting and typing gates. |
| NFR-17 [CORE] | OS/language matrix, lint/type/unit/integration/provenance/package/upload, release tagging/builds; failures block. | `.github/workflows/ci.yml`, `.github/workflows/release.yml` → CI workflow and release checks. |
| NFR-18 [CORE] | Install/demo README; methodology ≤1200 words; architecture/data flow; operations; ≥3 ADRs; metric-source provenance. | `README.md`, `docs/{methodology,architecture,operations,provenance}.md`, `docs/adr/` → `tests/contract/test_documentation.py`; evidence review. |
| NFR-19 [CORE] | Append-only hash-chained audit of dataset/model loads, exports, simulation sessions with specified actor/outcome fields. | `src/adapter/audit.py`, `migrations/0001_init.sql`, `src/cli.py` → `tests/integration/test_audit.py`. |
| NFR-20 [EXT] | Timestamped secret-free DB/artifact/config backup; checksum-verified restore and documented RPO. | `src/adapter/backup.py`, `src/cli.py`, `Makefile`, `docs/operations.md` → `tests/integration/test_backup.py`. |
| NFR-21 [CORE] | Missing model: service starts, readiness 503, UI disables prediction; corrupt dataset refused with `C9-DATA-001`. | `src/service/health.py`, `src/ui/app.py`, `src/adapter/datasets.py` → `tests/integration/test_degradation.py`. |
| NFR-22 [CORE] | Runtime dependency versions/licenses/CVE dates, root license, generated third-party notices. | `DEPENDENCIES.md`, `requirements.txt`, `LICENSE`, `THIRD_PARTY_NOTICES.md` → `tests/contract/test_dependencies.py`; actual audit evidence. |
| NFR-23 [EXT] | SemVer `VERSION`, per-phase changelog, artifact code version. | `VERSION`, `CHANGELOG.md`, `src/core/provenance.py` → `tests/contract/test_versioning.py`. |
| NFR-24 [CORE] | LLM use off default path, schema-validated, referenced before factual persistence; actor `ai` and human reviewer audited. | `src/adapter/audit.py`, `docs/operations.md` → `tests/integration/test_ai_audit.py` if applicable; clarify build-agent interpretation. |

# FR inventory

### Project v2 — individual traceability

Every implementation and test filename below is a proposed future location unless already present; none of the proposed test files exists today.

| ID / tier | Requirement and acceptance | Implementation / data → tests |
|---|---|---|
| FR-1 [CORE] | Registry headers and verified dataset hash/schema for both fixture and GRID adapters. | `src/adapter/datasets.py`, `src/adapter/grid.py`, `data/registry.json` → `tests/integration/test_dataset_registry.py`. |
| FR-2 [CORE] | `RoundRecord`, Pydantic `extra="forbid"`; invalid row raises indexed/field-specific `DataIntegrityError`. | `src/adapter/schemas.py`, `src/adapter/datasets.py` → `tests/unit/test_schemas.py`. |
| FR-3 [CORE] | `ingest --source fixture --dataset-id X`, validate/hash/register/audit; identical re-ingest no-op. | `src/cli.py`, `src/adapter/datasets.py`, `src/adapter/audit.py` → `tests/integration/test_ingest.py`. |
| FR-4 [CORE] | Initial migration creates `rounds`, `buy_records`, `dataset_registry`, `audit_log`, `schema_migrations`; startup reapplication safe. | `migrations/0001_init.sql`, `src/adapter/migrations.py` → `tests/integration/test_migrations.py`. |
| FR-5 [CORE] | Map/site/alive-count buckets; n<30 low confidence; content-addressed cache. | `src/core/bucketing.py`, `src/service/cache.py` → `tests/unit/test_bucketing.py`, `tests/integration/test_cache.py`. |
| FR-6 [CORE] | k-means k=4 seed 42, deterministic labels; absent coordinates → `None`. | `src/core/clustering.py`, `data/parameters.json` → `tests/unit/test_clustering.py`, `tests/property/test_determinism.py`. |
| FR-7 [CORE] | Frozen feature spec; offline logistic regression, five-fold ROC-AUC/Brier, serialized coefficients/hash; arithmetic inference, no runtime training. | `src/core/train.py`, `src/core/model.py`, `model_spec.json`, `model.json`, `docs/methodology.md` → `tests/unit/test_model.py`, `tests/property/test_determinism.py`. |
| FR-8 [CORE] | Registry maps model hash to training time, dataset ID/hash, metrics and spec version; service loads by hash, mismatch fails readiness. | `models/registry.json`, `src/adapter/models.py`, `src/service/health.py` → `tests/integration/test_model_registry.py`. |
| FR-9 [CORE] | Enumerate ≤8 items, report `TRUNCATED` if over; minimal threshold set from parameters; removal invariant; literal no-viable result. | `src/core/solver.py`, `data/parameters.json` → `tests/unit/test_solver.py`, `tests/property/test_solver.py`. |
| FR-10 [CORE] | Empirical `now_gain` and `next_gain` with each n; zero next gain → `UNBOUNDED`; low support → `INSUFFICIENT DATA`; sourced/design costs. | `src/core/eco.py`, `data/utility_costs.json` → `tests/unit/test_eco.py`. |
| FR-11 [CORE] | Top-two utility patterns per opponent/map/site with frequencies and n; sum ≤1. | `src/core/profiler.py` → `tests/unit/test_profiler.py`, `tests/property/test_profiler.py`. |
| FR-12 [EXT] | Held-out reliability data and calibration error via `eval` report; no automatic action. | `src/core/calibration.py`, `src/cli.py`, `docs/eval.md` → `tests/unit/test_calibration.py`, `tests/golden/test_eval.py`. |
| FR-13 [CORE] | Only listed health, readiness, metrics, opponents, retake, eco and card routes; request/response Pydantic models forbid extras. | `src/service/app.py`, `src/service/schemas.py` → `tests/integration/test_api.py`, `tests/contract/test_openapi.py`. |
| FR-14 [CORE] | Committed `docs/openapi.json` matches live schema; client uses generated types or thin typed wrapper. | `docs/openapi.json`, `src/ui/client.py` → `tests/contract/test_openapi.py`. |
| FR-15 [CORE] | Every API error has code/message/request ID/remediation; known codes include `C9-DATA-001`, `C9-MODEL-002`, `C9-INSUFFICIENT-003`. | `src/service/errors.py`, `src/core/errors.py` → `tests/integration/test_errors.py`. |
| FR-16 [CORE] | Request ID middleware injects IDs into every log and `X-Request-Id` response header. | `src/service/tracing.py`, `src/service/logging.py` → `tests/integration/test_tracing.py`. |
| FR-17 [CORE] | LRU plus on-disk cache keyed by dataset/model/parameters/query hashes; hit/miss metrics and committed load scenario. | `src/service/cache.py`, `tests/load/locustfile.py` → `tests/integration/test_cache.py`, `tests/load/test_budgets.py`. |
| FR-18 [EXT] | Configurable per-endpoint rate/body caps; excess returns `C9-RATE-004` and `Retry-After`. | `src/service/limits.py`, `src/service/config.py` → `tests/integration/test_limits.py`. |
| FR-19 [EXT] | Local analyst/coach/viewer, argon2id hashes in SQLite, role permissions, HttpOnly cookie; no external IdP. | `src/service/auth.py`, `migrations/0001_init.sql` or later approved migration → `tests/integration/test_auth.py`. |
| FR-20 [CORE] | V1 card sections plus complete provenance and `card_sha256`; identical re-export; golden test. | `src/core/cards.py`, `src/adapter/artifacts.py` → `tests/golden/test_cards.py`. |
| FR-21 [CORE] | Evaluate/advise/export audit rows include chain fields; `audit verify` detects tampering. | `src/adapter/audit.py`, `src/cli.py` → `tests/integration/test_audit.py`. |
| FR-22 [EXT] | Artifact listing endpoint; content-addressed output and index. Subject to allowlist conflict. | `src/service/artifacts.py`, `out/index.json` → `tests/integration/test_artifacts.py`. |
| FR-23 [CORE] | Streamlit calls only FastAPI, configured via `C9_API_URL`; no UI analytics. | `src/ui/app.py`, `src/ui/client.py` → `tests/integration/test_ui_client.py`. |
| FR-24 [CORE] | Every rendered metric has inline n and tooltip dataset ID/model hash/generated time; distinct insufficient-data badge. | `src/ui/app.py`, `src/ui/client.py` → `tests/integration/test_ui_provenance.py`. |
| FR-25 [CORE] | Complete keyboard walkthrough and documented contrast/focus screenshots. | `src/ui/app.py`, `docs/a11y.md` → `tests/integration/test_ui_accessibility.py`. |
| FR-26 [CORE] | API failure banner/retry; readiness 503 disables predictions and displays reason. | `src/ui/app.py`, `src/ui/client.py` → `tests/integration/test_degradation.py`. |
| FR-27 [EXT] | User-visible strings extracted behind `t()` with `locales/en.json`. | `src/ui/i18n.py`, `locales/en.json` → `tests/unit/test_i18n.py`. |

# V1 reconciliation and blockers

### V1 disposition

- **Applicable baseline detail, subject to verified data and v2 precedence:** the three adapter method signatures `list_series(league, season)`, `get_rounds(series_id)`, `get_economy(series_id)` and isolation of GRID names in adapters; fixture-first/offline default and unconfigured GRID failure; `RoundRecord` fields/ranges and the ≥400 labeled-round fixture with explicit synthetic header; fixed logistic-regression feature list, 5-fold ROC-AUC/Brier and offline training; cluster k=4/seed 42 and no invented coordinates; threshold enumeration and minimality; empirical eco terms and per-term n; top-two opponent patterns; card template sections; dashboard workflow; provenance and offline/determinism tests. Apply only as detail under the corresponding explicit v2 FR/NFR, and stop if a field or source cannot be established honestly.
- **Superseded or deepened:** v1 FR-1 adapter selection → v2 FR-1–4 registry/schema/ingest/migrations; v1 FR-2–7 → v2 FR-5–11 plus model registry FR-8; v1 FR-8 → v2 FR-20 plus full NFR-14 provenance; v1 FR-9 → v2 FR-23–26 thin service client and accessibility; v1 FR-10 CLI → v2 ingest/eval/audit commands and reproducibility contract. Preserve old `out/cards/<opponent_id>.md` behavior only where compatible with approved v2 FR-20/FR-22 design; do not silently implement optional FR-22.
- V1 alone requests a card footer with three provenance values; v2 NFR-14 adds all six. V1's low-confidence predictive result remains governed by literal `INSUFFICIENT DATA`. V2 adds fixed stack, registries, stricter contracts and audit; the v1 non-goals still apply.

### Conflicts, missing inputs, and approval stops

1. **Endpoint conflict:** EXT FR-22 explicitly requires `GET /artifacts`, while the v2 guardrail prohibits endpoints outside FR-13's exact list. Do not implement that route until requirements are reconciled.
2. **Foundation gate ordering:** Foundation demands green `/readyz`, but readiness requires a loaded verified model; FR-7/8 model work comes later in Core. Keep the stated gate and flag it blocked pending a human-approved ordering/acceptance resolution; do not claim readiness green or quietly relax it.
3. **Tier conflict:** shared contract says EXT must exist with tests, while v2 sequencing says EXT may be cut and must not block CORE. Resolve delivery expectations with the requirements owner; CORE remains first under project governance.
4. **Artifact determinism:** `generated_at` UTC and `card_sha256` must coexist with byte-identical re-export. Human approval is required for timestamp reuse/canonicalization and a non-self-referential card hash definition. Dataset/header checksum serialization likewise requires an agreed non-self-referential rule.
5. **Data absent/incomplete:** no ≥400-row fixture, registry, model/spec, utility cost table, or training metrics exist. V1's `RoundRecord` lacks coordinates, opponent ID, and the purchase/next-round relationships needed by clustering, profiler and eco analysis; `BuyRecord` and reliable round linkage need an approved schema and real or visibly synthetic source. Missing support must remain `INSUFFICIENT DATA`; do not fabricate data. Confirm the domain meaning of the v1 `defuse_kits` feature before encoding it.
6. **External contracts:** GRID methods are specified internally but external endpoints, fields, auth, versions and permissions are not verified. Before any live integration, consult official GRID documentation and record exact URL, access date, version and evidence; obtain credentials only through approved channels. GRID remains a safe unconfigured stub until then. Verify utility cost source and patch or mark approved design values as such.
7. **Approval/security:** approve material ADRs and schema/API/security choices before implementation. Dependency additions require approval, exact pins, licenses, and real CVE scan evidence. EXT argon2id/session/roles and audit actor/reviewer semantics require security-boundary approval. Confirm how NFR-24 applies to build-agent activity.
8. **Scaffold conflicts:** CI only runs a partial existence check; `scripts/check_provenance.py` intentionally exits unimplemented; most Make targets print placeholders; Docker/compose are not deployable; parameters/config/env are incomplete. Three ADR files exist but are not accepted. No claim follows from a structural file existing.
9. **Other ambiguity:** define exact available-coordinate and feature inputs, model-missing versus dataset-corrupt startup behavior, metric support propagation, threshold tie ordering and truncation selection, CV/held-out dataset split, stable error/status mapping, cache invalidation, and offline bundle environment before their respective slices. Do not invent decisions or metrics.

# Phase gates and first slice

### Phase gates — exact v2 build order

1. **Foundation:** NFR-1, 2, 3, 5, 6, 7; FR data layer and migrations. Gate: service starts, `/readyz` green, checksum enforced. Currently blocked by missing prerequisites and the readiness/model sequencing conflict.
2. **Core:** deepened analytics FRs plus property/determinism tests. Gate: 100× determinism and ≥80% core coverage.
3. **Service & contract:** FastAPI host, OpenAPI, error envelope, tracing, health/metrics. Gate: contract test and p95 load budget.
4. **Artifacts & audit:** NFR-14 provenance and hash-chained audit/verification. Gate: golden files and audit chain.
5. **UI:** thin client, provenance hover, accessibility walkthrough, degradation. Gate: signed a11y checklist.
6. **Hardening [EXT]:** implement only applicable, explicitly tagged EXT requirements after CORE and approvals; generic cross-project sequencing items do not authorize new RetakeLab features.
7. **Docs & video:** ADRs, architecture, operations, methodology, and three-minute offline demo. Cross-cutting security, packaging, full `make gate`, and offline verification remain required where specified; no gate is currently asserted passed.

### Proposed first CORE slice — approval only

Limit work to the **typed exception hierarchy portion of NFR-5**: introduce a common base plus `ConfigError`, `DataIntegrityError`, `InsufficientDataError`, `NotFoundError`, and `ValidationError` in proposed `src/core/errors.py`, with offline unit tests in proposed `tests/unit/test_errors.py`. Use only the Python standard library in implementation. Do not add error codes, HTTP statuses, response envelopes, imports from external packages, schema, datasets, services, endpoints, or dependencies in this slice. Later approved slices must complete those NFR-5 requirements; this slice alone cannot satisfy the full NFR.

After approval for implementation, run available offline checks honestly, record exact commands and actual output, and report unavailable tools rather than install them without approval. Keep the repository unchanged until then.

# Delivery Steps

### ✓ Step 1: Define base and initial typed errors
The NFR-5 error module defines a common base and the configuration and data-integrity exception types.

- After explicit approval, add `src/core/errors.py` using only the Python standard library.
- Add focused offline cases in `tests/unit/test_errors.py` for type relationships and preserved error messages.
- Do not introduce stable codes, HTTP behavior, dependencies, data, schema, or service integration.

### ✓ Step 2: Complete the exception taxonomy
The remaining NFR-5 exception classes are available and covered by focused offline tests.

- Add `InsufficientDataError`, `NotFoundError`, and `ValidationError` to `src/core/errors.py`.
- Extend `tests/unit/test_errors.py` to cover all five named types without asserting invented codes or statuses.
- Run available offline checks and report exact commands, outputs, and unavailable tools; do not claim the complete NFR-5 is satisfied.

### ✓ Step 3: Foundation dependencies and tooling
Pin the approved Foundation runtime and development tools, configure packaging and quality tools, and record versions, purposes, licenses, and scan evidence.

- Update the approved dependency manifests, `pyproject.toml`, `DEPENDENCIES.md`, and `.gitignore`.
- Install only the approved pins into the project `.venv`; do not install globally.

### * Step 4: Foundation core contracts
Implement pure error contracts, canonical hashing, typed records, dataset validation, and pure audit hashing with focused unit/property coverage.

- Extend `src/core/errors.py`; add `src/core/hashing.py`, `records.py`, `datasets.py`, and `audit.py`.
- Add offline tests for codes/envelopes, validation, checksum canonicalization, and deterministic audit hashes.

###   Step 5: Database migrations and adapters
Implement the approved schema and I/O boundaries for migrations, registry, SQLite storage, fixture loading, GRID safe stub, and chained audit persistence.

- Add `migrations/0001_init.sql` and the planned adapter modules.
- Add migration, registry, integrity, adapter, and append-only audit integration tests.

###   Step 6: Foundation service and CLI
Wire validated configuration, structured logging, readiness, error handling, request IDs, `/readyz`, and ingest/serve commands.

- Add the planned service modules and `src/cli.py`; expose no routes beyond approved Foundation scope.
- Add config/logging/readiness/CLI and offline serve smoke tests.

###   Step 7: Synthetic fixture and real ingest
Generate the explicitly labeled synthetic fixture from documented design parameters and register it only through the implemented ingest path.

- Add the planned generator, fixture, parameters, and registry artifacts.
- Verify deterministic generation, checksum/schema enforcement, and idempotent ingestion.

###   Step 8: Structural checks and CI gates
Replace applicable structural placeholders with executable Foundation checks and wire repository quality/security gates.

- Update `scripts/check_enterprise.py`, `Makefile`, and `.github/workflows/ci.yml` as scoped in the approved plan.
- Run the real configured checks; do not represent unavailable tools or later-phase checks as passing.

###   Step 9: Foundation documentation and acceptance
Document verified Foundation behavior, requirement traceability, operations, architecture, provenance, and accepted ADR decisions; then execute final phase gates and stop.

- Update only the planned docs using verified implementation and test evidence.
- Report each Foundation requirement as PASS or BLOCKED and do not begin Core analytics.