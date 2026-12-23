Enterprise-Grade Requirement Docs (v2) — Three Projects
0. Preamble: what "enterprise-grade" means here, and the one risk to manage
"Enterprise-grade from day 1" is legitimate, but the naive reading — more features — will break the anti-drift architecture we built in v1 and will not ship in a hackathon window. So this update defines enterprise-grade as operational excellence around a focused feature set, expressed as measurable non-functional requirements (NFRs) plus a small number of deepened features. Feature count goes up modestly; enforceability goes up a lot.

Three rules carry over unchanged from v1 and are now more important, not less:

R8 (no scope expansion) still applies. Everything below has an ID and a test.

R1/R4/R5/R7 (provenance, synthetic labeling, design parameters, INSUFFICIENT DATA) still apply. Enterprise adds more provenance (checksums, model hashes, audit actors), never less.

Two-tier delivery is mandatory. Every requirement is tagged [CORE] (must ship, must be demoed) or [EXT] (must exist in repo with tests, may not appear in the 3-minute demo). This is how you get enterprise quality without an unshippable backlog. A judge who clones the repo sees [EXT]; a judge who watches the video sees [CORE].

Honest scope note: three enterprise projects in one hackathon window is a stretch. The realistic play is: ship [CORE] to a high polish bar, land [EXT] as tested code plus docs, and let the repo carry the enterprise story. The tiering below is designed for exactly that.

1. Document 0 — Shared Contract v2 (all projects inherit this)
docs/requirements/00-shared-contract.md — replace v1 with this. Keep it byte-identical across all three repos.

1.1 Stack, now fixed per category
Category	Language	IDE	Service/UI	Persistence	Test
1 RetakeLab	Python 3.11+	PyCharm Pro	FastAPI (service) + Streamlit (client)	SQLite + JSON artifacts	pytest, hypothesis, locust
2 CommsPlaybook	Python 3.11+	PyCharm Pro	FastAPI + Streamlit	SQLite + JSON artifacts	pytest, hypothesis, locust
3 CommsClock	C# / .NET 8	Rider	Avalonia + MVVM	JSON files + SQLite	xUnit, FsCheck, Avalonia.Headless
No additional runtime dependency without an entry in DEPENDENCIES.md (name, purpose, license, CVE scan date).

1.2 NFR baseline (all projects, all tiers unless marked)
ID	Requirement	Acceptance (measurable)	Tier
NFR-1	Layered configuration	Precedence: defaults → config/app.yaml → env (C9_*) → CLI flags. Schema validated at startup with pydantic-settings / IOptions<T> + ValidateOnStart. Invalid config exits non-zero with a field-level message, not a stack trace.	CORE
NFR-2	Secrets hygiene	No secret in git. .env.example documents every key. Startup fails if a required secret is missing. gitleaks runs in CI.	CORE
NFR-3	Structured logging	JSON lines to stdout + rotating file. Every line has ts, level, logger, event, request_id, dataset_id. No PII. Log level configurable.	CORE
NFR-4	Health & metrics	/healthz (liveness), /readyz (readiness: config loaded, dataset checksum verified, model loaded). /metrics exposes Prometheus text: request count, latency histogram, cache hits, INSUFFICIENT DATA count. Cat 3: equivalent status file + --health CLI.	CORE
NFR-5	Error taxonomy	Typed exception hierarchy (ConfigError, DataIntegrityError, InsufficientDataError, NotFoundError, ValidationError) mapped to stable error codes C9-<DOMAIN>-<NNN> and HTTP statuses. Every API error returns {code, message, request_id, remediation}.	CORE
NFR-6	Dataset integrity	Every dataset has dataset_id, schema_version, sha256, row_count, synthetic flag, created_at. Loader verifies checksum and schema; mismatch → DataIntegrityError, refuse to serve.	CORE
NFR-7	Schema migrations	Versioned migrations (migrations/0001_init.sql …) applied idempotently on startup; schema_migrations table records applied versions. Downgrade path documented.	CORE
NFR-8	Performance budgets	Cat 1/2: p95 API latency < 300 ms for cached reads, < 2 s for cold compute on fixture scale; memory < 1 GB. Cat 3: state transition < 16 ms, full round cycle < 60 s, cold start < 5 s. Budgets asserted in a test, not aspirational.	CORE
NFR-9	Determinism	All computation pure functions of (inputs, model.json, parameters.json, dataset checksum). No random without an explicit seed recorded in the output. Determinism test runs each core function 100× and compares hashes.	CORE
NFR-10	Security baseline	Input validation on every boundary. No eval/dynamic SQL. Parameterized queries only. Path traversal guard on any file path derived from input. bandit (Py) / analyzers with TreatWarningsAsErrors (.NET) in CI. Dependency audit (pip-audit / dotnet list package --vulnerable).	CORE
NFR-11	Accessibility	Cat 1/2 UI: WCAG 2.1 AA — keyboard-only operation, visible focus, contrast ≥ 4.5:1, semantic labels, no color-only encoding. Cat 3: full keyboard play, high-contrast mode, 14pt minimum for the "design model" disclaimer. An a11y checklist in docs/a11y.md with screenshots.	CORE
NFR-12	i18n readiness	No user-facing string literals in code. Strings live in locales/en.json and load through a lookup function. English only ships; the extraction is the requirement.	EXT
NFR-13	Packaging & offline	Python: Dockerfile (multi-stage, non-root, pinned base digest) + docker-compose.yml; pip wheel output; make offline-bundle produces a self-contained dir that runs with networking disabled. .NET: dotnet publish -r <rid> --self-contained -p:PublishSingleFile=true, plus a Windows installer script.	CORE
NFR-14	Artifact provenance	Every exported artifact (card, report, script, result) embeds: dataset_id, dataset_sha256, model_sha256, parameters_sha256, code_version (git SHA), generated_at (UTC). Artifact is re-derivable: same inputs → same bytes.	CORE
NFR-15	Test pyramid	Unit (≥ 80% line coverage on src/core), integration (adapter + service + DB), contract (OpenAPI schema vs. client), golden-file (artifacts byte-compared), property-based (invariants on core functions). pytest / dotnet test runs offline. Coverage gate in CI.	CORE
NFR-16	Static analysis & typing	Python: ruff (lint + format check), mypy --strict on src/core and src/service. .NET: dotnet format --verify-no-changes, nullable enabled, warnings as errors. All in CI.	CORE
NFR-17	CI pipeline	.github/workflows/ci.yml: matrix (OS, language version) → lint → type → unit → integration → provenance check → package → artifact upload. Fails on any violation. A release workflow tags and builds distributables.	CORE
NFR-18	Documentation set	README.md (install/run/demo), docs/methodology.md (≤ 1200 words), docs/architecture.md (component diagram + data flow), docs/operations.md (runbook: start, stop, rotate logs, rebuild dataset, restore backup), docs/adr/NNNN-*.md (≥ 3 ADRs: adapter boundary, model choice, storage choice), docs/provenance.md (metric → source table).	CORE
NFR-19	Audit trail	Append-only audit table / JSONL: ts, actor, action, target, dataset_id, model_sha256, outcome. Every export, every dataset load, every model load, every simulation session writes an entry. Tamper-evident: each line chains prev_hash.	CORE
NFR-20	Backup & failure recovery	make backup produces a timestamped archive of DB + artifacts + config (no secrets). make restore verifies checksum and restores. Documented recovery point objective in docs/operations.md. Cat 3: on crash, leaderboard file is atomically written (temp + rename) so a power cut cannot corrupt it.	EXT
NFR-21	Graceful degradation	If model file is missing → service starts, /readyz returns 503 with reason, UI shows "Model unavailable" and disables prediction, does not crash. If dataset checksum fails → refuse to serve, log C9-DATA-001.	CORE
NFR-22	Dependency hygiene	DEPENDENCIES.md lists every runtime dep with version pin, license, last CVE scan. LICENSE at root (MIT or Apache-2.0). THIRD_PARTY_NOTICES.md generated.	CORE
NFR-23	Versioning & release	SemVer. VERSION file. Changelog (CHANGELOG.md) with an entry per phase gate. Artifacts record code_version.	EXT
NFR-24	Human-in-the-loop for AI	Any LLM use (Junie in build, or optional runtime assist) is: (a) off the default path, (b) output-validated against the fixed schema, (c) never persisted as a factual claim without a ref, (d) logged as actor=ai, reviewed_by=<human> in the audit trail.	CORE
1.3 Repo layout v2
text
/README.md  LICENSE  CHANGELOG.md  VERSION  DEPENDENCIES.md  THIRD_PARTY_NOTICES.md
/Makefile  docker-compose.yml  Dockerfile | *.csproj
/.github/workflows/ci.yml  release.yml
/config/app.yaml  .env.example
/data/fixtures/*.json          # dataset header block w/ checksum
/data/parameters.json          # design constants w/ rationale
/migrations/0001_init.sql
/src/adapter/  /src/core/  /src/service/  /src/ui/
/tests/unit/  /tests/integration/  /tests/contract/  /tests/golden/  /tests/property/
/scripts/check_provenance.py  scripts/check_enterprise.py
/docs/architecture.md  methodology.md  operations.md  provenance.md  a11y.md  jetbrains-log.md
/docs/adr/0001-*.md ...
/.idea/  .junie/  .air/        # committed
1.4 Definition of Done v2
make gate passes: check-req → lint → type → test → demo → provenance → check-enterprise → check-log.

Coverage ≥ 80% on src/core; mypy --strict clean; ruff clean.

/healthz and /readyz respond correctly; determinism test passes 100×.

Every exported artifact carries the full provenance block (NFR-14).

docs/operations.md lets a stranger start, back up, and restore the app.

3-minute demo video recorded against the offline build.
