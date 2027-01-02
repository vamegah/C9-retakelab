---
sessionId: session-261223-155953-ahmd
---

# Scope and evidence

### Current approved scope and execution update (2026-12-26)

- RetakeLab targets all permitted VALORANT competitions in the official Sky's The Limit 2026 GRID starter dataset; Cloud9 is one selectable team, not a scope filter.
- Source repository: `https://github.com/cloud9esports/stl-hackathon-2026-grid-starter`, reviewed at commit `af2355877299e99b27e247951415e6fb5a40fc82`. The application source path is `STL_DATA_DIR`; no live API key or API call is part of this direction.
- New requirement IDs are NFR-25 and FR-28–FR-41 in `docs/requirements/project-v2.md`. The tracked registry remains fixture-only; all GRID-derived state and caches stay in ignored local runtime storage.
- Foundation, FR-32–33, and the FR-34 backend/API are implemented; the FR-34 UI remains blocked by the documented Pillow advisory and is deferred under the approved sequencing exception. The current authorized slice implements source-supported FR-35–37 evidence; stop before FR-38–39 pending separate approval.
- The current external checkout's `HEAD` was verified at `af2355877299e99b27e247951415e6fb5a40fc82`; all 857 indexed event feeds and 856 declared ability supplements are present outside this repository. Full all-series raw ingestion and its unchanged-source repeat passed; the FR-35–37 source test is bounded to one dynamically selected eligible series and is not an all-series analytics run.

### Historical discovery outcome (before Foundation implementation)

This discovery snapshot is retained as historical context; current implementation status is in `docs/implementation-status.md`.

- Authority: `docs/requirements/00-shared-contract.md` → `docs/requirements/project-v2.md` → non-conflicting `docs/requirements/project-v1-baseline.md`; `AGENTS.md` and `.junie/guidelines.md` impose additional execution controls. V1 and v2 reuse FR numbers for different requirements; never treat an ID as interchangeable across versions.
- `README.md` and `docs/implementation-status.md` identify an unimplemented v2 scaffold. `src/` contains only four layer README files; `tests/` contains only README files. No runtime implementation, executable tests, fixture dataset, model, dataset registry, or SQL migration was found. All three ADRs are **PROPOSED**, not accepted.
- `data/parameters.json`, `config/app.yaml`, `.env.example`, `Dockerfile`, `docker-compose.yml`, `Makefile`, and both checker scripts are placeholders or partial scaffolding. CI only invokes the partial structural checker. `requirements.txt` contains no pinned packages; `DEPENDENCIES.md` contains no approved versions or scans.
- No application files were changed, dependencies installed, live services contacted, credentials created, or tests executed. No pass or compliance claim is made.

### Traceability convention

The original inventory covers the pre-update `NFR-1`–`NFR-24` and `FR-1`–`FR-27`; the approved update adds NFR-25 and FR-28–FR-41 in `docs/requirements/project-v2.md`. Proposed paths remain plans, not proof of implementation. Source-derived fixtures, metadata, registry state, and caches must not be committed.

### Original scope limits (superseded only by the approved scope update)

The current scope specifically adds competition-wide team/player intelligence and coaching evidence; unrelated generic scouting, draft tools, placement heatmaps, live tracking, video/CV, player ratings, full-round probability, deep learning, runtime training, external IdP, and a second datastore remain out of scope. Never invent data, fields, metrics, or implementation status. CORE comes first; do not partially build EXT.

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

### Historical conflicts and current approval stops

The original discovery blockers below are retained where useful but updated for the approved local starter-dataset direction and current implementation evidence.

1. **Endpoint conflict:** EXT FR-22 explicitly requires `GET /artifacts`, while the v2 guardrail prohibits endpoints outside FR-13's exact list. Do not implement that route until requirements are reconciled.
2. **Foundation readiness scope — resolved by owner approval 2026-12-23:** Foundation `/readyz` covers config, migrations, and the verified fixture/normalized dataset; the model check is explicitly `not_implemented` until FR-7/8. Do not claim model readiness early.
3. **Tier conflict:** shared contract says EXT must exist with tests, while v2 sequencing says EXT may be cut and must not block CORE. Resolve delivery expectations with the requirements owner; CORE remains first under project governance.
4. **Artifact determinism:** `generated_at` UTC and `card_sha256` must coexist with byte-identical re-export. Human approval is required for timestamp reuse/canonicalization and a non-self-referential card hash definition. Dataset/header checksum serialization likewise requires an agreed non-self-referential rule.
5. **Data/metric limits:** no empirical model, model spec, utility-cost source, or training metrics exist. FR-35 map/round, FR-36 player, and FR-37 ability mappings are limited to documented fields and tested formulas; pistol/economy classifications remain unavailable. V1 `RoundRecord` does not provide all event-level features. Confirm the v1 `defuse_kits` meaning before encoding it in later retake analytics.
6. **External source contract:** the live GRID API is superseded by the pinned official starter repository at commit `af2355877299e99b27e247951415e6fb5a40fc82`. The current complete external checkout was verified at that commit, with all 857 indexed event feeds and 856 declared ability supplements present. One bounded real-source series/supplement was verified for FR-35–37; no all-series metric run is claimed. Do not add a live API client or copy source data into this repository.
7. **Approval/security:** approve material ADRs and schema/API/security choices before implementation. Dependency additions require approval, exact pins, licenses, and real CVE scan evidence. EXT argon2id/session/roles and audit actor/reviewer semantics require security-boundary approval. Confirm how NFR-24 applies to build-agent activity.
8. **Remaining scaffold work:** `scripts/check_provenance.py`, packaging/Docker/compose, release, full provenance, load, and later API/UI gates remain incomplete. ADR-0001/0003 are accepted for Foundation; ADR-0002 remains proposed. A file's existence is not completion evidence.
9. **Other ambiguity:** define exact available-coordinate and feature inputs, model-missing versus dataset-corrupt startup behavior, metric support propagation, threshold tie ordering and truncation selection, CV/held-out dataset split, stable error/status mapping, cache invalidation, and offline bundle environment before their respective slices. Do not invent decisions or metrics.

# Phase gates and first slice

### Phase gates — updated v2 build order

1. **Foundation:** NFR-1, 2, 3, 5, 6, 7, 25; FR-1–4 and FR-28–31. Gate: validated `STL_DATA_DIR`, dynamic full-index discovery, metadata resolution, eligibility/exclusion reporting, per-series content hashes/status, streamed ingestion, fixture/normalized-dataset checksum enforcement, and no GRID-derived Git content. `/readyz` is scoped per the 2026-12-23 owner approval; its model check remains `not_implemented` until FR-7/8.
2. **Core reconstruction and features:** FR-32–33. Gate: independent session sequencing, partial-state merge, reversals/rollbacks, missing-vs-zero, and source provenance validated with offline synthetic tests and permitted source checks.
   **Approved FR-34 exception (2026-12-25):** implement only FR-34 source projection and `POST /segments/filter` before broader service/UI work; that backend slice is complete. **Approved sequencing update (2026-12-26):** defer only the FR-34 UI controls because its dependency security gate is blocked, and allow the FR-35–37 source-supported metric component slice before FR-38–39. FR-34 remains partial; this does not authorize other FR-13 or FR-23–26 work.
3. **Core analytics and model registry:** FR-5–11 and FR-35–37. The bounded FR-35–37 implementation slice is complete; the larger phase gate remains open. Gate: only verified source-supported metrics, each with a defined denominator, `n`, context, and provenance; 100× determinism and ≥80% `src/core` coverage.
4. **Coaching and benchmarking:** FR-38–39. Gate: context-qualified comparisons and evidence-backed, sample-labeled, non-causal recommendations; unresolved metric-specific confidence thresholds block affected recommendations.
5. **Service & contract:** remaining FR-13–18 plus filter contracts from FR-40. Gate: exact route allowlist, strict schemas, tracing, and load budget; the FR-34-only route is covered by its approved exception above.
6. **Artifacts & audit:** NFR-14, NFR-19, FR-20–21. Gate: full provenance, byte-identical exports, and verified audit chain.
7. **UI:** remaining FR-23–26, FR-40, NFR-11. Gate: competition-wide selection, metric provenance, accessibility, and graceful degradation. FR-34 UI controls remain deferred until a Streamlit/Pillow candidate passes the dependency security gate; no other UI work was authorized early.
8. **Hardening [EXT]:** implement only applicable, explicitly tagged EXT requirements after every CORE gate passes; EXT must not block CORE.
9. **Docs & video:** architecture, operations, methodology, provenance, accepted ADRs, and offline demo based only on verified implementation evidence.

### Completed first slice of the revised Foundation phase

The **FR-28 dynamic series discovery** slice is complete: `STL_DATA_DIR` is validated, the standard-library CSV reader enumerates every row in `val/series.csv`, feed/supplement paths are confined, and synthetic multi-competition tests plus a pinned-source full-index check pass. No series ID is hardcoded and no source metadata is copied into tests.

The local `.zst` reader is approved in principle, but any package must still have an exact pin, license, CVE evidence, manifest entry, and actual scan before use. Do not download/decompress the full corpus. Run offline tests and report exact commands/results; no compliance claim follows from documentation alone.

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

### ✓ Step 4: Foundation core contracts
Implement pure error contracts, canonical hashing, typed records, dataset validation, and pure audit hashing with focused unit/property coverage.

- Extend `src/core/errors.py`; add `src/core/hashing.py`, `records.py`, `datasets.py`, and `audit.py`.
- Add offline tests for codes/envelopes, validation, checksum canonicalization, and deterministic audit hashes.

### ✓ Step 5: Database migrations and adapters
Implement the approved schema and I/O boundaries for migrations, registry, SQLite storage, fixture loading, GRID safe stub, and chained audit persistence.

- Add `migrations/0001_init.sql` and the planned adapter modules.
- Add migration, registry, integrity, adapter, and append-only audit integration tests.

### ✓ Step 6: Foundation service and CLI
Wire validated configuration, structured logging, readiness, error handling, request IDs, `/readyz`, and ingest/serve commands.

- Add the planned service modules and `src/cli.py`; expose no routes beyond approved Foundation scope.
- Add config/logging/readiness/CLI and offline serve smoke tests.

### ✓ Step 7: Synthetic fixture and real ingest
Generate the explicitly labeled synthetic fixture from documented design parameters and register it only through the implemented ingest path.

- Add the planned generator, fixture, parameters, and registry artifacts.
- Verify deterministic generation, checksum/schema enforcement, and idempotent ingestion.

### ✓ Step 8: Structural checks and CI gates
Replace applicable structural placeholders with executable Foundation checks and wire repository quality/security gates.

- Update `scripts/check_enterprise.py`, `Makefile`, and `.github/workflows/ci.yml` as scoped in the approved plan.
- Run the real configured checks; do not represent unavailable tools or later-phase checks as passing.

### ✓ Step 9: Foundation documentation and acceptance
Document verified Foundation behavior, requirement traceability, operations, architecture, provenance, and accepted ADR decisions; then execute final phase gates and stop.

- Update only the planned docs using verified implementation and test evidence.
- Report each Foundation requirement as PASS or BLOCKED and do not begin Core analytics.

### ✓ Step 10: Formalize the VALORANT-wide product scope
Revise the authoritative project requirements and phase plan to reflect the approved all-permitted-competitions direction before implementation.

- Add explicit, traceable FR/NFR IDs for dataset discovery, eligibility, streaming ingestion, reconstruction, competition intelligence, coaching evidence, and cross-competition UX.
- Preserve existing requirement history and CORE/EXT sequencing; identify unresolved source-data and acceptance questions without inventing answers.
- Update implementation status to distinguish implemented Foundation behavior from newly scoped, unimplemented requirements; do not modify application code in this step.

### ✓ Step 11: Implement revised Foundation discovery slice
Implement and verify FR-28 only before advancing to subsequent Foundation requirements.

- Add validated `STL_DATA_DIR` configuration and the dynamic `val/series.csv` reader with safe feed/supplement path resolution.
- Add offline synthetic unit tests for multiple competitions, missing files, duplicate/invalid IDs, path traversal, and newly added index rows.
- Verified with focused tests; the configured-index integration test parsed all rows from the configured source path. Its local Git origin/revision was not inspected; the all-series run later counted 857 rows.
- Do not ingest feeds, add a decompression dependency, change persistent schema, or claim full Foundation acceptance in this slice.

### ✓ Step 12: Resolve metadata identity and eligibility
Inspect the official metadata contract, then implement FR-29 and FR-30 with field-level validation and explicit completeness/exclusion reasons.

- Use only verified metadata table headers and relationships; preserve GRID IDs and do not infer missing dimensions.
- Add offline synthetic tests for identity resolution, valid/invalid sessions, incomplete games, missing-versus-zero, and exclusion reasons.
- Do not begin analytics or event reconstruction until the exact source fields and eligibility rules are verified.
- All six metadata tables and configured VALORANT game sessions passed the source-contract integration test; the local source path's Git origin/revision was not inspected.

### ✓ Step 13: Stream feeds and optional supplements
Implement FR-31 as a bounded streaming reader for the per-series zstd JSONL feeds and optional ability supplements.

- Add one exact, approved, license-recorded zstandard runtime pin, then run dependency/CVE scans before installing it in `.venv`.
- Validate feed paths under `STL_DATA_DIR`, report absent/missing files explicitly, and yield one JSON object at a time without materializing the full corpus.
- Add synthetic compressed-stream tests and an optional configured-source smoke check; do not reconstruct events or persist derived records in this slice.
- Synthetic zstd/JSONL tests passed; the configured-source check found no compressed feed files. No real feed or corpus was decoded, so FR-31 remains partial pending complete source files and full-run verification.

### ✓ Step 14: Resolve Foundation ingestion and registry blockers
Confirm source availability and obtain approval for the local per-series persistence boundary before changing the database schema.

- The official documentation is pinned at `af2355877299e99b27e247951415e6fb5a40fc82`; the process-configured sparse source path has no event feeds and its Git origin/HEAD was not inspected. An attempted feed fetch failed for lack of disk space, so no real event record was streamed.
- The user approved SQLite and the two-table registry/session schema; no schema was changed during this decision step.

### ✓ Step 15: Add approved GRID registry migration
Implement the approved SQLite registry/session schema and adapter persistence boundary.

- Add `migrations/0002_grid_series_registry.sql` with `grid_series_registry` and `grid_game_sessions`; store only IDs, content hashes, statuses/completeness, and reason arrays, never raw event payloads or names.
- Add parameterized adapter operations and unit/integration tests for constraints, composite keys, idempotent upserts, foreign keys, and transaction rollback.
- Do not wire feed ingestion or add API routes in this slice; retain the Foundation gate until end-to-end status recording is integrated.
- The migration/store tests, audit transaction tests, full suite, and configured source checks passed; the store is intentionally not wired into the GridAdapter yet.

### ✓ Step 16: Wire Foundation GRID ingestion
Connect the dynamic source index, streamed feeds, metadata eligibility, and local SQLite registry as one incremental Foundation ingest path.

- Hash each compressed source file in bounded reads; when unchanged, preserve no-op behavior. Missing event feeds and optional supplements receive explicit per-series status rather than silent omission.
- Stream each series one at a time, validate the event JSONL, assess metadata game sessions, and persist hashes/status/session eligibility plus chained audit rows in one transaction.
- Add offline synthetic tests for repeat ingestion, changed hashes, missing/corrupt inputs, multiple sessions, and rollback; verify the configured source index/metadata without materializing the full corpus or claiming real feed coverage.
- The owner approved the raw-series registry/normalized-dataset boundary and all-series CLI semantics: `ingest --source grid` processes every index row, with each `series_id` as the raw registry key; NFR-6 applies to later normalized datasets.
- Do not reconstruct rounds, compute analytics, implement API routes, or start the next CORE phase in this step.
- Synthetic all-series CLI tests and source-index/metadata checks passed; no real-feed decode or full corpus run is claimed because the configured checkout contains no feeds.

### ✓ Step 17: Foundation acceptance and phase report
Run final Foundation gates, inspect the complete application diff for source-data leakage, update traceability, and stop with PASS or BLOCKED evidence.

- Run the full offline suite, lint/format, strict type checks, structural/security/dependency checks, and fixture CLI smoke.
- Review all changed and untracked files; never stage the external source repository or derived GRID data.
- Report every Foundation requirement explicitly and do not begin Core reconstruction or analytics in this execution.
- Final verification: 375 tests passed with 99.43% `src/core` coverage; Ruff, strict mypy, structural, Bandit, dependency, and synthetic-generator checks passed. The pinned sparse source run recorded 857 series/2,081 game sessions but has no compressed event feeds, so Foundation remains BLOCKED and no Core work started.
- `git diff --check` reports one trailing blank line at EOF in `.env.example`; no source feed payloads or derived GRID rows are tracked in the application repository.

### ✓ Step 18: Prepare complete external source checkout
- Create a full working checkout of the pinned official starter repository outside the application repository, without decompressing feeds.
- Configure `STL_DATA_DIR` for source validation and future IDE processes only after verifying the checkout.
- Confirm every feed and optional supplement referenced by `val/series.csv` is present; preserve the existing sparse checkout and keep source data out of application Git.

### ✓ Step 19: Re-run bounded Foundation source verification
- Run configured-index/metadata checks and the existing one-record real-feed smoke against the complete external checkout; do not run all-series ingestion or decompress the full corpus.
- Run the full offline suite and Foundation lint, type, structural, security, dependency, and fixture-ingest gates; inspect the application diff and Git status for source-data leakage.
- Update Foundation traceability and acceptance evidence with exact results. If any gate or source contract fails, mark Foundation BLOCKED and stop; do not begin Core reconstruction or analytics.

### ✓ Step 20: Run authorized full all-series GRID ingestion
- Supersede Step 19's bounded-only restriction for this execution, as explicitly requested by the user on 2026-12-25.
- Verify `STL_DATA_DIR` points to the pinned complete external checkout and inspect available storage, existing local database state, and the GRID CLI's all-series behavior before running.
- Run `ingest --source grid` for every indexed VALORANT series, using bounded streaming; keep source files and GRID-derived runtime state outside application Git, and do not start reconstruction, analytics, or later phases.
- Record the exact command and outcome in implementation status; inspect Git status and diff for source-data leakage. If prerequisites or ingestion fail, preserve evidence and leave Foundation blocked.

### ✓ Step 21: Implement FR-32–33 event reconstruction and feature provenance
- Inspect the verified event and ability feed schemas and current streaming/eligibility contracts before defining reconstruction semantics; do not infer absent fields or undocumented ordering rules.
- Implement pure, deterministic reconstruction for independent feed sessions, partial-state merge, reversals/rollbacks, and missing-versus-zero handling, preserving source event provenance.
- Implement only features supported by verified reconstructed fields, with eligibility, denominator, support `n`, and provenance enforced; unsupported measures remain unavailable.
- Add offline synthetic tests for session isolation, partial states, reversals, rollbacks, missing values, and feature provenance, plus bounded checks against the pinned source where suitable.
- Run focused tests, the full offline suite, coverage, lint, strict typing, and applicable security/structural checks; update requirement traceability and evidence. Stop before FR-34 or later phases.

### ✓ Step 22: Implement FR-34 competition segmentation
- Inspect the pinned source metadata/index and existing reconstructed records to determine which FR-34 dimensions are actually supported; preserve stable GRID IDs and do not infer unavailable dimensions.
- Add pure, deterministic filtering for supported competition/event, tournament, region, stage, season, team, player, series, map, agent, patch, and attack/defense-side values; return explicit availability information for unsupported dimensions and retain competition context.
- Add offline synthetic tests for supported-dimension filtering, combined filters, stable identifiers/context, and explicit unavailable-dimension behavior; do not copy source rows or identities into tests.
- Run focused tests, the full offline suite, coverage, lint, strict typing, and applicable security/structural checks; update traceability and evidence. Stop before FR-35–37 or later phases.

### ✓ Step 23: Formalize the approved FR-34 service/UI exception
- Record the owner-approved sequencing exception: implement only FR-34 source projection, filter service contract, and UI controls before FR-35–39 and before the broader service/UI phase.
- Amend FR-13 to allow only the purpose-limited `POST /segments/filter` route for FR-34; keep all other route additions, including FR-40 browsing, blocked pending their own approval.
- Update the phase order and FR-34 acceptance wording; do not implement application code in this documentation slice.

### ✓ Step 24: Implement FR-34 source projection and service API
- Build source-resolved `CompetitionSegment` records only from verified metadata/reconstruction fields; preserve GRID IDs and context, with ambiguous or absent dimensions explicitly unavailable.
- Implement strict request/response models and the approved `POST /segments/filter` endpoint; do not add any other route or begin unrelated FR-13/FR-23–26 requirements.
- Add offline synthetic tests for source projection, endpoint contracts/errors, filter combinations, and unavailable dimensions; run focused and applicable backend gates, update traceability, and stop with the UI explicitly blocked.
- Configured-source metadata projection covered all indexed series and metadata game sessions (20,879 segment rows, 857 series, 2,081 game sessions); no event feed was read. The full offline suite passed 423 tests with 4 source-dependent skips and 89.58% `src/core` coverage; Ruff, strict mypy, Foundation structural checks, Bandit, and both current-manifest dependency audits passed.

### ! Step 25: Defer the FR-34 UI controls
- Resume only when an exact Streamlit/Pillow dependency set is available and the actual dependency audit passes; record version, purpose, license, and scan evidence before installation into `.venv`.
- Implement a thin UI filter flow that calls FastAPI only, exposes the FR-34 dimensions and availability, and does not implement broader FR-40 exploration or analytics.
- Add offline UI/client tests, run focused and applicable gates, update FR-34 traceability, and stop before FR-35–39. Do not ignore or suppress dependency findings to force a pass.
- Current blocker: no Streamlit dependency was added or installed; defer this UI slice until a candidate dependency set passes the required security audit.

### ✓ Step 26: Implement FR-35–37 source-supported metric components
- Defer FR-34 UI controls without claiming FR-34 complete; its Streamlit/Pillow security blocker remains in the implementation status.
- Inspect the verified event, ability-supplement, reconstruction, eligibility, and identity contracts before selecting any metrics or joins; document exact source fields, formulas, eligible denominators, missing-value behavior, `n`, and provenance.
- Implement only source-supported FR-35 team/round, FR-36 player/agent, and FR-37 ability calculations; join supplements only by `grid_event_id`, retain unmatched/missing counts, and leave unsupported measures unavailable.
- Add offline synthetic tests for metric calculations, eligibility and denominator boundaries, missing-versus-zero behavior, identity resolution, supplement joins/unmatched records, and provenance; add bounded permitted source checks without copying source rows or identities.
- Run focused tests, the full offline suite with `src/core` coverage, lint, strict typing, and applicable security/structural checks; update requirement traceability and evidence. Stop before FR-38–39 and all later phases.
- Verification: final full suite passed 459 tests in 170.51s with 88.32% `src/core` coverage; Ruff, strict mypy (41 files), Foundation structural checks, Bandit, and both dependency audits passed. The dynamic source check used one eligible series/supplement only. FR-35 pistol/economy remain explicitly unavailable, and FR-35–37 remain partial pending source-scale validation; no FR-38–39 work started.

### ✓ Step 27: Implement FR-38 contextual benchmarks
- Compare only like-for-like source-backed FR-35–37 metric evidence with matching metric definitions and context; retain each side's entity identity, context, support `n`, and source provenance.
- Add offline tests for team, player, and competition comparisons, context mismatch, missing support, and descriptive non-causal reporting; do not invent metric formulas or a small-sample cutoff.
- Do not infer or emit FR-39 coaching rules as part of this step. After FR-38 verification, record the remaining FR-39 policy blocker and stop before FR-40.

### ! Step 28: Prepare FR-39 coaching threshold proposals without activation
- Inventory every implemented FR-35–37 metric with verified source fields, formula, numerator/denominator, eligibility, support `n`, and provenance; distinguish unavailable metrics rather than proposing unsupported calculations.
- Add `docs/coaching-threshold-proposals.md` and a proposed `data/coaching_thresholds.json` contract with candidate rules explicitly marked unapproved and not consumed by application code.
- Add a separate, versioned schema for future approved coaching-threshold configuration with auditable approval metadata and the fixed `n >= 30` gate; keep candidates inactive and add no configuration consumer.
- Add offline tests for candidate threshold boundaries, missing values, the fixed `n < 30` low-confidence gate, and unsupported metrics; tests must prove proposal-only inputs cannot emit recommendations.
- Update traceability and stop for owner approval; do not alter ingestion, metric formulas, API/UI, or activate any candidate threshold.
- The approved-config schema and focused tests were added, but verification is blocked: the pytest launch and even `Get-Location` returned Windows exit code `-1066598274` with no output. Do not claim this step passed until the terminal is available and the focused tests run.

### ! Step 29: Activate approved FR-39 coaching rules
- Begin only after the owner explicitly approves the exact metric-specific thresholds, evidence-quality rules, actions, measurable outcomes, and approval/version fields.
- Implement only approved rules; preserve context, dataset identity, `n`, FR-33 source provenance, and non-causal language. Low-confidence evidence must not produce definitive coaching.
- Add tests for approved boundaries, missing values, sample-size gates, unsupported metrics, action/outcome evidence, and provenance; do not begin FR-40 or later phases in this slice.