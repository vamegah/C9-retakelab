# Implementation Status

## Decision

**Overall project: incomplete. Foundation phase: BLOCKED under the approved 2026-12-24 scope update.** RetakeLab targets all permitted VALORANT competitions in the official Sky's The Limit 2026 GRID starter dataset via external `STL_DATA_DIR`. The configured external checkout is pinned to `af2355877299e99b27e247951415e6fb5a40fc82`; all 857 indexed event feeds and 856 referenced ability supplements are present. Bounded source checks parsed the index and metadata and streamed one real event record. Full all-series event/ability ingestion was not run because the approved plan prohibits decompressing the full corpus. Source data remains outside the application repository; round reconstruction, analytics, coaching, and UI remain unimplemented.

The requirements authority remains `docs/requirements/00-shared-contract.md` → `docs/requirements/project-v2.md` → non-conflicting details in `docs/requirements/project-v1-baseline.md`.

## Foundation requirement traceability

| ID / tier | Implementation → tests / evidence | Status |
|---|---|---|
| NFR-1 [CORE] | `src/service/config.py`; `tests/unit/test_config.py` covers defaults → YAML → environment → CLI, invalid fields, and validated `STL_DATA_DIR` configuration. | PASS for configuration behavior |
| NFR-2 [CORE] | `.env.example`, validated `C9_*` settings and `STL_DATA_DIR`, and `tests/unit/test_config.py` cover environment documentation and secret handling; PR #3 security/Gitleaks checks passed on head `111ea9e`. The obsolete `C9_GRID_API_KEY` setting has been removed. | PASS for current config/security scan |
| NFR-3 [CORE] | `src/service/logging_config.py`; `tests/unit/test_logging.py` covers JSON fields, levels, rotation, redaction, and one-line output; `tests/integration/test_service.py::test_request_id_is_server_generated_and_included_in_request_log` verifies request context. | PASS |
| NFR-5 [CORE] | `src/core/errors.py`, `src/service/app.py`; `tests/unit/test_errors.py` and `tests/integration/test_service.py` cover stable codes, the four-field envelope, and standard HTTP statuses: 404, 422, 500, and 503. `C9-MODEL-002` and `C9-RATE-004` remain reserved. | PASS |
| NFR-6 [CORE] | `src/core/datasets.py`, `src/adapter/registry.py`, `data/registry.json`; tests cover fixture schema/checksum/registry verification and corruption refusal. Per approved scope, raw GRID series use their separate local source registry; normalized GRID `Dataset` headers are not produced until later reconstruction. | PASS for fixture; normalized GRID dataset pending |
| NFR-7 [CORE] | `src/adapter/migrations.py`, `migrations/0001_init.sql`, and `migrations/0002_grid_series_registry.sql`; `tests/integration/test_migrations.py`, `tests/integration/test_grid_registry.py`, and `tests/unit/test_enterprise_check.py` cover transactional application, constraints, and idempotent reapplication. | PASS for schema/store mechanics |
| FR-1 [CORE] | `src/adapter/fixture.py`, `src/adapter/registry.py`, `src/adapter/series_index.py`, `src/adapter/grid_registry.py`, `src/adapter/grid.py`, and `src/service/grid_ingest.py`; synthetic all-series tests pass, and the configured full checkout exposes the pinned index and referenced files. | PARTIAL — bounded source checks pass; full-source all-series registry/ingest was not run |
| FR-2 [CORE] | `src/core/records.py`, `src/core/datasets.py`; `tests/unit/test_records.py::test_round_record_forbids_unknown_fields`, `test_round_record_rejects_out_of_contract_values`, and `tests/unit/test_datasets.py::test_invalid_row_raises_data_integrity_error_with_row_index_and_field`. | PASS |
| FR-3 [CORE] | `src/service/ingest.py`, `src/service/grid_ingest.py`, `src/cli.py`; fixture CLI and synthetic all-series tests cover idempotency, hashes, exclusions, and audits. The fixture CLI smoke returned `noop`; `--dataset-id` remains fixture/normalized-only. | PASS for the fixture-ingest contract; full-source GRID ingestion is tracked under FR-1/FR-31/FR-41 |
| FR-4 [CORE] | `migrations/0001_init.sql`, `src/adapter/migrations.py`; `tests/integration/test_migrations.py::test_initial_migration_creates_the_five_fr4_tables` and `test_reapplying_migrations_is_a_no_op`. | PASS |

## VALORANT-wide scope update traceability

These requirements were added to `docs/requirements/project-v2.md` on 2026-12-24. Proposed test paths are not present or run unless stated. The initial sparse-source run's origin/revision was not inspected; the current full external checkout and reviewed official repository documentation are pinned to commit `af2355877299e99b27e247951415e6fb5a40fc82`.

| ID [CORE] | Planned implementation → tests / evidence | Status |
|---|---|---|
| NFR-25 | `STL_DATA_DIR`, ignored local source state, fixture-only tracked registry, and local SQLite GRID tables; no source or derived rows are committed. | PARTIAL — complete external checkout verified; full-corpus ingestion intentionally not run |
| FR-28 | `src/adapter/series_index.py`; `tests/unit/test_series_index.py`, `tests/integration/test_series_discovery.py::test_discovers_every_series_in_the_configured_starter_index` cover dynamic rows, uniqueness, new rows, and path confinement. | PASS — all 857 rows parsed from the checkout pinned at `af2355877299e99b27e247951415e6fb5a40fc82` |
| FR-29 | `src/adapter/metadata.py`; `tests/unit/test_metadata.py` and `tests/integration/test_source_metadata.py::test_configured_metadata_tables_and_game_sessions_match_contract` cover all six tables, title-namespaced IDs, and session joins without copying source rows. | PASS against the configured metadata tables in the pinned checkout |
| FR-30 | `src/core/eligibility.py`, `src/adapter/metadata.py`, `src/adapter/grid_registry.py`, `src/service/grid_ingest.py`; pinned sparse-source run recorded 2,081 sessions: 1,983 eligible and 98 excluded, with reasons and audit. | PASS for session eligibility/exclusion recording; analytics consumers remain later-phase |
| FR-31 | `src/adapter/streaming.py`, `src/service/grid_ingest.py`; synthetic tests cover bounded parsing/hashes and missing feeds/supplements; the configured-source smoke streamed one real event record. | PARTIAL — representative real-feed streaming passed; no full-corpus decode was run |
| FR-32 | `src/core/reconstruction.py`; `tests/unit/test_reconstruction.py`, `tests/property/test_reconstruction.py` cover multiple sessions, partial states, reversals, and rollbacks. | NOT STARTED |
| FR-33 | `src/core/features.py`, `docs/provenance.md`; `tests/unit/test_feature_provenance.py` checks exact source fields, eligibility, numerator/denominator, support `n`, and missing-data behavior. | NOT STARTED |
| FR-34 | `src/core/filters.py`, later API/UI boundaries; `tests/unit/test_competition_filters.py` covers available dimensions and unavailable-dimension behavior. | NOT STARTED |
| FR-35 | `src/core/team_metrics.py`; `tests/unit/test_team_metrics.py` covers only field-supported, eligibility-aware calculations and denominators. | NOT STARTED — metric definitions pending source inspection |
| FR-36 | `src/core/player_metrics.py`; `tests/unit/test_player_metrics.py` covers only field-supported player/agent/plant/defuse metrics. | NOT STARTED — field coverage pending |
| FR-37 | `src/adapter/ability_supplements.py`, `src/core/ability_metrics.py`; `tests/unit/test_ability_join.py`, `tests/unit/test_ability_metrics.py` cover event-ID joins and unmatched records. | NOT STARTED — supplement not inspected |
| FR-38 | `src/core/benchmarks.py`; `tests/unit/test_benchmarks.py` checks context, sample sizes, and non-causal reporting. | NOT STARTED |
| FR-39 | `src/core/recommendations.py`; `tests/unit/test_recommendations.py` checks evidence, context, `n`, confidence labels, action, measurable outcome, and non-causal language. | BLOCKED — metric-specific thresholds/definitions need approval |
| FR-40 | `src/ui/` and service filter contracts; `tests/integration/test_competition_exploration.py` covers non-Cloud9 competition selection and available dimensions. | NOT STARTED |
| FR-41 | `src/adapter/grid_registry.py`, `src/service/grid_ingest.py`; `tests/integration/test_grid_ingest.py` covers per-series feed hashes, unchanged no-op, changed-content refresh, and no duplicates. Separate result-cache invalidation is not implemented. | PARTIAL — ingestion idempotency implemented; analytics cache pending |

## Remaining CORE requirements

`BLOCKED` means the complete requirement is not implemented or verified; listed partial evidence is not acceptance. Future test paths are proposed, not existing tests, unless explicitly stated.

| ID [CORE] | Current implementation / test evidence | Status |
|---|---|---|
| NFR-4 | `src/service/readiness.py` and `tests/integration/test_service.py` cover Foundation dataset readiness only. Full liveness, model readiness, and metrics modules/tests are absent. | BLOCKED |
| NFR-8 | No cache or load-budget implementation; planned `src/service/cache.py`, `tests/load/test_budgets.py`. | BLOCKED |
| NFR-9 | `src/core/hashing.py`, `src/core/datasets.py`, `src/core/audit.py`; `tests/property/test_core_properties.py` includes 100-run checksum, parse, canonical-hash, and audit-hash checks. Analytics/model computations and their artifacts are absent. | BLOCKED — partial Foundation determinism only |
| NFR-10 | CI Bandit/dependency scans pass; `tests/integration/test_store.py` covers parameterized hostile IDs. Complete path guards and planned security boundary suites are not implemented. | BLOCKED |
| NFR-11 | No UI/accessibility implementation; planned `src/ui/app.py`, `docs/a11y.md`, `tests/integration/test_ui_accessibility.py` are absent. | BLOCKED |
| NFR-13 | Docker/compose/package files remain non-deployable scaffold; no offline bundle test. `make build` does not exist and packaging is later-phase scope. | BLOCKED |
| NFR-14 | No exports or provenance module; `scripts/check_provenance.py` remains intentionally unimplemented. Golden/contract export tests are absent. | BLOCKED |
| NFR-15 | Foundation suites and property tests run; the latest full suite measured 99.43% `src/core` line coverage (278 statements). Contract/golden/load suites and complete pyramid enforcement remain absent. | BLOCKED — partial coverage evidence |
| NFR-16 | `Makefile` and `.github/workflows/ci.yml` configure Ruff and strict mypy. Both checks passed locally and in CI. | PASS |
| NFR-17 | PR #3 CI passed on head `111ea9e` for Ubuntu/Windows × Python 3.11/3.12 and security jobs. `release.yml` is still a placeholder; release tagging/build/upload are absent. | BLOCKED — release portion |
| NFR-18 | README, architecture, operations, provenance notes, and accepted ADRs now describe verified Foundation behavior. Methodology, full metric-source documentation, and offline demo/video evidence remain absent. | BLOCKED — partial docs |
| NFR-19 | `src/core/audit.py`, `src/adapter/audit.py`, `src/adapter/grid_registry.py`, and `tests/integration/test_grid_registry.py` cover hash-chained audit writes for registry/session changes in caller-owned transactions. Model/export and end-to-end session workflow coverage remains absent. | BLOCKED — partial audit scope |
| NFR-21 | Corrupt dataset refusal is covered by `tests/integration/test_service.py`; missing-model UI/readiness behavior is not implemented. | BLOCKED — partial degradation |
| NFR-22 | `DEPENDENCIES.md` records `zstandard==0.26.0`, BSD-3-Clause, and 2026-12-24 runtime/development audit results; `THIRD_PARTY_NOTICES.md` records its attribution. | BLOCKED — full notices generation and remaining evidence |
| NFR-24 | The runtime has no LLM feature. The requirement's application to build-agent activity and required actor/reviewer semantics remain unresolved; no such audit integration is claimed. | BLOCKED |
| FR-5 | No bucketing/cache implementation; planned `src/core/bucketing.py`, `tests/unit/test_bucketing.py`, `tests/integration/test_cache.py`. | BLOCKED |
| FR-6 | Coordinates may be absent in validated records, but clustering is absent; planned `src/core/clustering.py`, `tests/unit/test_clustering.py`. | BLOCKED |
| FR-7 | No model specification, trained model, metrics, or inference implementation; planned `src/core/train.py`, `src/core/model.py`, `tests/unit/test_model.py`. Synthetic data is not claimed as empirical model evidence. | BLOCKED |
| FR-8 | No model registry/loader; planned `models/registry.json`, `src/adapter/models.py`, `tests/integration/test_model_registry.py`. | BLOCKED |
| FR-9 | No threshold solver; planned `src/core/solver.py`, `tests/unit/test_solver.py`, `tests/property/test_solver.py`. | BLOCKED |
| FR-10 | No empirical economy calculations or approved utility-cost source; planned `src/core/eco.py`, `data/utility_costs.json`, `tests/unit/test_eco.py`. | BLOCKED |
| FR-11 | No opponent profiler; planned `src/core/profiler.py`, `tests/unit/test_profiler.py`. | BLOCKED |
| FR-13 | `src/service/app.py` exposes only `/readyz`; the complete API route allowlist and request/response models are absent. | BLOCKED |
| FR-14 | No committed `docs/openapi.json` or typed API client; planned contract test is absent. | BLOCKED |
| FR-15 | Foundation errors/envelopes and current-route status mappings exist; the full API error contract and model/rate error use are not implemented. | BLOCKED — partial error contract |
| FR-16 | `src/service/tracing.py`, `src/service/logging_config.py`; `tests/integration/test_service.py::test_request_id_is_server_generated_and_included_in_request_log` verifies the response header and request log. | PASS |
| FR-17 | No LRU/on-disk cache or load scenario; planned `src/service/cache.py`, `tests/integration/test_cache.py`, `tests/load/test_budgets.py`. | BLOCKED |
| FR-20 | No card renderer or exports; planned `src/core/cards.py`, `src/adapter/artifacts.py`, golden test absent. | BLOCKED |
| FR-21 | Audit persistence and pure chain verification exist; `audit verify` CLI and its tamper-detection integration contract are not implemented. | BLOCKED — partial audit mechanics |
| FR-23 | No Streamlit UI/API client; planned `src/ui/app.py`, `src/ui/client.py`, integration test absent. | BLOCKED |
| FR-24 | No rendered metrics or UI provenance display; planned UI test absent. | BLOCKED |
| FR-25 | No keyboard/contrast/accessibility UI evidence; planned `docs/a11y.md` and test absent. | BLOCKED |
| FR-26 | No UI failure/retry/readiness degradation behavior; planned client/UI test absent. | BLOCKED |

## EXT status

No EXT functionality has been implemented. `NFR-12`, `NFR-20`, `NFR-23`, `FR-12`, `FR-18`, `FR-19`, and `FR-27` are NOT STARTED. `FR-22` is BLOCKED by the conflict between its `/artifacts` route and the exact API allowlist; do not implement it until the requirements owner resolves that conflict.

## Gate evidence

- Prior local command `python -m pytest -q -p no:cacheprovider -W error::ResourceWarning --cov=src/core --cov-fail-under=80`: **300 passed**, 0 failures, 100% measured `src/core` line coverage (226 statements; threshold 80%).
- Prior scope-update command `& '.\.venv\Scripts\python.exe' '-m' 'pytest' '-W' 'error::ResourceWarning' '-p' 'no:cacheprovider' '--cov=src/core' '--cov-fail-under=80'`: **315 passed**, 0 failures, 100% measured `src/core` line coverage (226 statements).
- Focused command `& '.\.venv\Scripts\python.exe' '-m' 'pytest' '-p' 'no:cacheprovider' 'tests/unit/test_config.py' 'tests/unit/test_series_index.py' 'tests/integration/test_adapters.py' 'tests/integration/test_series_discovery.py' 'tests/unit/test_enterprise_check.py'`: **73 passed**.
- Prior focused command `& '.\.venv\Scripts\python.exe' '-m' 'pytest' '-p' 'no:cacheprovider' 'tests/unit/test_config.py' 'tests/unit/test_series_index.py' 'tests/unit/test_metadata.py' 'tests/unit/test_eligibility.py' 'tests/unit/test_streaming.py' 'tests/integration/test_adapters.py' 'tests/integration/test_series_discovery.py' 'tests/integration/test_source_metadata.py' 'tests/integration/test_source_streaming.py' 'tests/unit/test_enterprise_check.py'`: **111 passed** against the earlier incomplete source root; the later pinned-source run passed the real feed smoke test.
- Migration/store command `& '.\.venv\Scripts\python.exe' '-m' 'pytest' '-q' '-p' 'no:cacheprovider' 'tests/integration/test_migrations.py' 'tests/integration/test_grid_registry.py' 'tests/unit/test_enterprise_check.py'`: **42 passed in 8.32s**.
- Prior full-suite command `& '.\.venv\Scripts\python.exe' '-m' 'pytest' '-q' '-p' 'no:cacheprovider' '-W' 'error::ResourceWarning' '--cov=src/core' '--cov-fail-under=80'`: **368 passed in 24.06s**, 0 failures, 99.43% measured `src/core` coverage (278 statements; threshold 80%).
- All-series source command `& '.\.venv\Scripts\python.exe' '-m' 'src.cli' 'ingest' '--source' 'grid'` with process-local `STL_DATA_DIR` pinned to commit `af2355877299e99b27e247951415e6fb5a40fc82`: exit 0. SQLite query results: `grid_series_registry` 857 rows (857 `EXCLUDED`, 0 `INGESTED`, 0 `FAILED`); `grid_game_sessions` 2,081 rows (1,983 eligible, 98 excluded); `audit_log` 1,713 rows. The sparse checkout had no event feeds, so no event payload was read.
- Project lint/format commands from `Makefile` passed: Ruff check and format check over `src`, `tests`, `scripts/check_enterprise.py`, and `scripts/generate_synthetic_fixture.py`. Strict mypy passed for `src/core src/service` and the expanded `src/adapter` check.
- Ruff check and format, `mypy --strict src/core src/service`, `scripts/check_enterprise.py --root .`, Bandit, both `pip-audit` lock scans, and `scripts/generate_synthetic_fixture.py --check` all exited 0. Both dependency audits reported no known vulnerabilities.
- Default fixture CLI ingest exited 0 and returned status `noop`, dataset `retakelab-synthetic-v1`, 1,200 rows, `synthetic=true`.
- Prior GitHub Actions run `51608812483` for `b9a92c3` passed security and the Ubuntu/Windows × Python 3.11/3.12 quality matrix.
- PR #3 head `111ea9e` passed both Foundation quality runs, both security runs (including Gitleaks), and GitGuardian; no failures were reported.
- `make`, local gitleaks, and actionlint are unavailable on this machine. Equivalent runnable Python checks were executed directly. `make build` has no target and no Foundation packaging equivalent; NFR-13 is pending. `scripts/check_provenance.py` was not run because no exports exist and NFR-14 is pending.

- Earlier full-suite rerun `& '.\.venv\Scripts\python.exe' '-m' 'pytest' '-q' '-p' 'no:cacheprovider' '-W' 'error::ResourceWarning' '--cov=src/core' '--cov-fail-under=80'`: **368 passed in 45.33s**, 0 failures, 99.43% measured `src/core` coverage (278 statements; threshold 80%).

- Prior full-suite rerun `& '.\.venv\Scripts\python.exe' '-m' 'pytest' '-q' '-p' 'no:cacheprovider' '-W' 'error::ResourceWarning' '--cov=src/core' '--cov-fail-under=80'`: **375 passed in 41.00s**, 0 failures, 99.43% measured `src/core` coverage (278 statements; threshold 80%). It confirmed missing-feed handling; no real source feed was decoded.

- Prior final regression command `& '.\.venv\Scripts\python.exe' '-m' 'pytest' '-q' '-p' 'no:cacheprovider' '-W' 'error::ResourceWarning' '--cov=src/core' '--cov-fail-under=80'`: **375 passed in 15.21s**, 0 failures, 99.43% `src/core` line coverage (278 statements).
- Sparse-source command `& '.\.venv\Scripts\python.exe' '-m' 'src.cli' 'ingest' '--source' 'grid'` exited 0 with process-configured `STL_DATA_DIR` and SQLite at `var/grid_ingest_validation.db`. SQLite counts: 857 series (857 excluded for missing event feed, 0 ingested, 0 failed), 2,081 game sessions (1,983 eligible, 98 excluded), and 1,713 audit rows; no event payload was read. The local checkout revision was not verified.
- Final `git diff --check origin/main...HEAD` reports one added blank line at EOF in `.env.example`; other changed lines have no whitespace errors. Git also emits expected LF-to-CRLF conversion warnings.

- Offline suite with `STL_DATA_DIR` unset: **372 passed, 3 skipped in 17.55s**, 99.43% `src/core` coverage (278 statements); the three skips are source-dependent integration checks.
- Configured source-streaming command `& '.\.venv\Scripts\python.exe' '-m' 'pytest' '-q' '-p' 'no:cacheprovider' 'tests/integration/test_source_streaming.py'`: **1 failed in 3.74s** because the current `STL_DATA_DIR` checkout has no referenced event feeds; no decoder code ran.

- 2026-12-25 source availability check: `STL_DATA_DIR=C:\projects\stl-hackathon-2026-grid-starter-complete`, pinned commit `af2355877299e99b27e247951415e6fb5a40fc82`; 857 index rows, 0 missing event feeds, 856 supplement references, 0 missing supplements. The source checkout is detached and clean; it remains outside application Git.
- Focused source command `& '.\.venv\Scripts\python.exe' '-m' 'pytest' '-q' '-p' 'no:cacheprovider' 'tests/unit/test_series_index.py' 'tests/unit/test_metadata.py' 'tests/unit/test_streaming.py' 'tests/integration/test_series_discovery.py' 'tests/integration/test_source_metadata.py' 'tests/integration/test_source_streaming.py'`: **33 passed in 4.52s**, including the one-record real-feed smoke.
- Full suite command `& '.\.venv\Scripts\python.exe' '-m' 'pytest' '-q' '-p' 'no:cacheprovider' '-W' 'error::ResourceWarning' '--cov=src/core' '--cov-fail-under=80'`: **375 passed in 33.24s**, 0 failures, 0 skips, 99.43% `src/core` line coverage.
- Ruff check and format check passed for `src`, `tests`, and the two Foundation scripts; strict mypy passed for `src/core src/service` (16 files) and `src/adapter` (13 files).
- `scripts/check_enterprise.py --root .` passed its Foundation checks and reported the end-to-end GRID adapter/registry/CLI acceptance as pending. Bandit and both runtime/development `pip-audit` scans passed; both audits reported no known vulnerabilities.
- `scripts/generate_synthetic_fixture.py --check` confirmed the fixture matches generator output. `python -m src.cli ingest --source fixture` returned `noop`, dataset `retakelab-synthetic-v1`, 1,200 rows, `synthetic=true`.
- Full all-series GRID CLI ingestion and full-corpus decompression were not run, per the plan's explicit limit. `git diff --check` passed; application Git status showed only plan/documentation edits, and `var/retakelab.db` is ignored.

## Acceptance and next phase

Fixture checks for NFR-1, NFR-2, NFR-3, NFR-5, NFR-6, NFR-7, and FR-2–FR-4 pass. FR-28–30 pass against the complete pinned index and metadata; FR-31 has synthetic coverage and a one-record real-feed smoke. FR-1, FR-31, FR-41, and NFR-25 remain **PARTIAL** because the full-source all-series ingest was not run, and the configured structural checker does not evaluate that end-to-end acceptance. FR-3's fixture-ingest contract passes; it does not by itself establish GRID ingestion. The Foundation phase remains **BLOCKED**, not accepted; do not begin Core reconstruction or analytics.
