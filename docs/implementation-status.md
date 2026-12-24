# Implementation Status

## Decision

**Overall project: incomplete. Foundation phase: BLOCKED.** Official GRID documentation now confirms the Open Access Central Data and Series State endpoints and API-key authentication, but FR-1 still lacks an authenticated schema fingerprint and a permitted VALORANT series response to verify the mapping into the internal records. The user confirmed eligible access, local normalized persistence, and read-only verification permission, but no series ID was available and no key was present in the agent process. Do not start the next CORE phase until FR-1 is implemented and verified or the requirements owner approves fixture-only acceptance for this gate. No Core analytics or EXT features were started.

The requirements authority remains `docs/requirements/00-shared-contract.md` → `docs/requirements/project-v2.md` → non-conflicting details in `docs/requirements/project-v1-baseline.md`.

## Foundation requirement traceability

| ID / tier | Implementation → tests / evidence | Status |
|---|---|---|
| NFR-1 [CORE] | `src/service/config.py`; `tests/unit/test_config.py` covers defaults → YAML → environment → CLI, invalid fields, and source configuration. | PASS |
| NFR-2 [CORE] | `.env.example`, validated `C9_*` settings, required GRID secret; `tests/unit/test_config.py` covers secret handling. Gitleaks ran successfully in CI run `51608812483`. | PASS |
| NFR-3 [CORE] | `src/service/logging_config.py`; `tests/unit/test_logging.py` covers JSON fields, levels, rotation, redaction, and one-line output; `tests/integration/test_service.py::test_request_id_is_server_generated_and_included_in_request_log` verifies request context. | PASS |
| NFR-5 [CORE] | `src/core/errors.py`, `src/service/app.py`; `tests/unit/test_errors.py` and `tests/integration/test_service.py` cover stable codes, the four-field envelope, and standard HTTP statuses: 404, 422, 500, and 503. `C9-MODEL-002` and `C9-RATE-004` remain reserved. | PASS |
| NFR-6 [CORE] | `src/core/datasets.py`, `src/adapter/registry.py`, `data/registry.json`; `tests/unit/test_datasets.py`, `tests/integration/test_registry.py`, and `tests/integration/test_service.py` cover schema/checksum/registry verification and corrupted-data refusal. | PASS |
| NFR-7 [CORE] | `src/adapter/migrations.py`, `migrations/0001_init.sql`; `tests/integration/test_migrations.py` and `tests/unit/test_enterprise_check.py` cover transactional application and idempotent reapplication. `docs/operations.md` records the no-down-migration/manual verified-copy policy. | PASS |
| FR-1 [CORE] | Fixture and registry path: `src/adapter/fixture.py`, `src/adapter/registry.py`; `tests/integration/test_adapters.py`, `tests/integration/test_registry.py`, and `tests/integration/test_store.py`. Official GRID Central Data/Series State Open Access endpoints and `x-api-key` authentication are documented in ADR-0001; exact schema-to-record mapping and an authorized series response remain unverified. `GridAdapter` remains a no-network `NotConfigured` stub. | BLOCKED — GRID part |
| FR-2 [CORE] | `src/core/records.py`, `src/core/datasets.py`; `tests/unit/test_records.py::test_round_record_forbids_unknown_fields`, `test_round_record_rejects_out_of_contract_values`, and `tests/unit/test_datasets.py::test_invalid_row_raises_data_integrity_error_with_row_index_and_field`. | PASS |
| FR-3 [CORE] | `src/service/ingest.py`, `src/cli.py`; `tests/integration/test_cli.py::test_generated_fixture_is_ingested_and_registered_idempotently` and `test_ingest_cli_is_idempotent`. Default CLI ingest also returned `noop` for the verified fixture. | PASS |
| FR-4 [CORE] | `migrations/0001_init.sql`, `src/adapter/migrations.py`; `tests/integration/test_migrations.py::test_initial_migration_creates_the_five_fr4_tables` and `test_reapplying_migrations_is_a_no_op`. | PASS |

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
| NFR-15 | Foundation suites and property tests run; local `src/core` line coverage is 100%. Contract/golden/load suites and complete pyramid enforcement remain absent. | BLOCKED — partial coverage evidence |
| NFR-16 | `Makefile` and `.github/workflows/ci.yml` configure Ruff and strict mypy. Both checks passed locally and in CI. | PASS |
| NFR-17 | CI OS/Python matrix and quality/security jobs pass. `release.yml` is still a placeholder; release tagging/build/upload are absent. | BLOCKED — release portion |
| NFR-18 | README, architecture, operations, provenance notes, and accepted ADRs now describe verified Foundation behavior. Methodology, full metric-source documentation, and offline demo/video evidence remain absent. | BLOCKED — partial docs |
| NFR-19 | `src/core/audit.py`, `src/adapter/audit.py`, migration triggers, and `tests/integration/test_audit_log.py` cover append-only chain mechanics and current dataset events. Model/export/session coverage is absent. | BLOCKED — partial audit scope |
| NFR-21 | Corrupt dataset refusal is covered by `tests/integration/test_service.py`; missing-model UI/readiness behavior is not implemented. | BLOCKED — partial degradation |
| NFR-22 | `DEPENDENCIES.md` lists pinned packages, licenses, and scan evidence; local and CI dependency audits pass. `THIRD_PARTY_NOTICES.md` is not generated from the lock. | BLOCKED — notices/evidence |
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

- Local command `python -m pytest -q -p no:cacheprovider -W error::ResourceWarning --cov=src/core --cov-fail-under=80`: **300 passed**, 0 failures, 100% measured `src/core` line coverage (226 statements; threshold 80%).
- Ruff check and format, `mypy --strict src/core src/service`, `scripts/check_enterprise.py --root .`, Bandit, both `pip-audit` lock scans, and `scripts/generate_synthetic_fixture.py --check` all exited 0. Both dependency audits reported no known vulnerabilities.
- Default fixture CLI ingest exited 0 and returned status `noop`, dataset `retakelab-synthetic-v1`, 1,200 rows, `synthetic=true`.
- GitHub Actions run `51608812483` for commit `b9a92c3`: security and all four Ubuntu/Windows × Python 3.11/3.12 quality jobs passed, including gitleaks, Bandit, dependency audits, lint, formatting, strict typing, and coverage tests. GitHub reported non-blocking Node.js 20 deprecation annotations for the configured actions.
- `make`, local gitleaks, and actionlint are unavailable on this machine. Their local commands are not claimed as passed; CI ran the gitleaks action, and the equivalent runnable Python checks were executed directly. `make build` has no target and no Foundation packaging equivalent; NFR-13 is pending. `scripts/check_provenance.py` was not run because no exports exist and NFR-14 is pending.

## Acceptance and next phase

Foundation checks for NFR-1, NFR-2, NFR-3, NFR-5, NFR-6, NFR-7, and FR-2–FR-4 pass. FR-1 passes for the fixture path; the public GRID endpoint and authentication surface are documented, but the authenticated schema-to-record mapping and a permitted VALORANT series response are not verified. Therefore the Foundation phase is **BLOCKED**, not accepted. The next CORE phase is **Core**; do not begin it until the user reviews this report and resolves the FR-1 gate.
