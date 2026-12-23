# Enterprise Requirements v2

2. Document 1 — C9 RetakeLab v2 (Category 1: VAL/GC)
2.1 Scope elevation
v1 MVP: single-bucket retake probability + threshold solver + eco rule + card export.
v2 enterprise: a versioned data pipeline with integrity guarantees, a FastAPI service with typed contracts, a model registry with lifecycle, an RBAC-lite workspace with an audit trail, a caching layer with performance budgets, and a reproducible offline bundle.

2.2 Non-goals (unchanged, still enforced)
Draft tools · pre-plant placement heatmaps · live in-game tracking · VOD/CV analysis · player ratings · full-round win probability · generic scouting database UI · deep learning · runtime retraining.

2.3 Data layer (new)
ID	Requirement	Acceptance	Tier
FR-1	Dataset registry	data/registry.json lists datasets with the NFR-6 header block. Loader verifies sha256 and schema_version; FixtureAdapter and GridAdapter both go through the registry.	CORE
FR-2	Schema validation	RoundRecord pydantic model with extra="forbid". Invalid fixture row → DataIntegrityError with row index and field, not a silent skip.	CORE
FR-3	Incremental ingest CLI	python -m src.cli ingest --source fixture --dataset-id X validates, hashes, writes registry entry, emits audit line. Idempotent: re-ingest of identical content is a no-op.	CORE
FR-4	Migration runner	migrations/0001_init.sql creates rounds, buy_records, dataset_registry, audit_log, schema_migrations. Applied on service start; re-run is idempotent.	CORE
2.4 Core analytics (deepened from v1)
ID	Requirement	Acceptance	Tier
FR-5	Bucketing	(map, site, attackers_alive, defenders_alive); n < 30 → low_confidence=True; bucket stats cached with content-addressed key.	CORE
FR-6	Plant clustering	k-means k=4, seed 42, deterministic; plant_cluster=None when coordinates absent (no invention). Re-run yields identical labels (hash test).	CORE
FR-7	Retake model	Logistic regression, feature list frozen in model_spec.json; offline train.py reports ROC-AUC + Brier with 5-fold CV into docs/methodology.md; coefficients → model.json with model_sha256. Inference is pure arithmetic. No runtime training.	CORE
FR-8	Model registry	models/registry.json maps model_sha256 → {trained_at, dataset_id, dataset_sha256, metrics, spec_version}. Service loads by hash; /readyz fails if hash mismatch.	CORE
FR-9	Threshold solver	Subset enumeration capped at 8 items (else TRUNCATED); returns minimal_viable_set at threshold 0.50 from parameters.json; removing any item drops p below threshold (property test). NO VIABLE RETAKE — CONSERVE UTILITY when none.	CORE
FR-10	Eco conservation advisor	now_gain, next_gain empirical with n for each term; next_gain == 0 → UNBOUNDED; either term n < 30 → INSUFFICIENT DATA. Cost table cites patch version + source URL or is marked source: design.	CORE
FR-11	Opponent profiler	Top-2 utility patterns per (opponent, map, site) with frequency and n; frequencies sum ≤ 1.0.	CORE
FR-12	Confidence calibration report	python -m src.cli eval --out docs/eval.md produces reliability diagram data + calibration error on held-out fixtures. Reported, not acted on automatically.	EXT
2.5 Service & API (new)
ID	Requirement	Acceptance	Tier
FR-13	FastAPI service	Endpoints: GET /healthz, GET /readyz, GET /metrics, GET /opponents, POST /retake/evaluate, POST /eco/advise, GET /cards/{opponent_id}. Request/response models are pydantic with extra="forbid".	CORE
FR-14	OpenAPI contract	/openapi.json generated and committed to docs/openapi.json; contract test asserts live schema matches committed file. Client (Streamlit) uses generated types or a thin typed wrapper.	CORE
FR-15	Error envelope	All errors return {code, message, request_id, remediation} with codes from NFR-5 (C9-DATA-001, C9-MODEL-002, C9-INSUFFICIENT-003, …).	CORE
FR-16	Request tracing	Middleware assigns request_id, injects into every log line and every response header X-Request-Id.	CORE
FR-17	Caching layer	LRU + on-disk cache keyed by (dataset_sha256, model_sha256, parameters_sha256, query_hash). Cache hit/miss counters exposed in /metrics. p95 budget from NFR-8 asserted in a load test (locust scenario committed).	CORE
FR-18	Rate limit & body size cap	Configurable per-endpoint request cap and max body size; exceeding returns C9-RATE-004 with Retry-After. Local-tool default is generous; the enforcement path is what is tested.	EXT
FR-19	RBAC-lite	Local accounts (analyst, coach, viewer) with hashed passwords (argon2id) in SQLite. viewer can read cards, analyst can run evaluation, coach can export. Session token in HttpOnly cookie. No OAuth, no external IdP.	EXT
2.6 Artifacts & audit (deepened)
ID	Requirement	Acceptance	Tier
FR-20	Coach card export v2	Fixed template (v1 sections preserved) plus a Provenance footer with the full NFR-14 block and a card_sha256. Re-export of unchanged inputs is byte-identical. Golden-file test.	CORE
FR-21	Audit trail	Every evaluate/advise/export writes an audit_log row (ts, actor, action, target, dataset_id, model_sha256, outcome, prev_hash, hash) — hash-chained. python -m src.cli audit verify walks the chain and reports tampering.	CORE
FR-22	Artifact listing	GET /artifacts lists generated cards with hashes and timestamps; out/ is content-addressed by default (out/<sha256>.md + out/index.json).	EXT
2.7 UI (Streamlit, enterprise posture)
ID	Requirement	Acceptance	Tier
FR-23	Thin client	Streamlit calls the FastAPI service only; no analytics logic in the UI process. Config points at C9_API_URL.	CORE
FR-24	Provenance on every number	Each rendered metric shows n= inline and a hover/tooltip with dataset_id, model_sha256, generated_at. INSUFFICIENT DATA rendered as a distinct badge, not blank.	CORE
FR-25	Accessibility	Keyboard-only walkthrough of the full flow passes; contrast and focus states documented in docs/a11y.md with screenshots.	CORE
FR-26	Graceful degradation	API unreachable → banner + retry button, no crash. /readyz 503 → prediction controls disabled with the reason shown.	CORE
FR-27	i18n extraction	All strings in locales/en.json behind a t() lookup.	EXT
2.8 Drift guardrails v2 (additions to v1)
Agent must refuse to: add a draft module, add heatmaps, add player ratings, add a model more complex than logistic regression, add runtime training, add an external IdP, add a second datastore beyond SQLite + files, add any endpoint not in FR-13, add any feature not tagged in this doc.

---

# Shared CI and guard updates

5. CI & guard updates (all projects)
5.1 Add scripts/check_enterprise.py
Extends check_provenance.py with structural checks. Exit non-zero on any miss:

Check	Rule
docs/adr/ has ≥ 3 .md files	NFR-18
docs/architecture.md, operations.md, provenance.md, a11y.md exist and are non-empty	NFR-18
.github/workflows/ci.yml exists and references lint, type, test, provenance	NFR-17
DEPENDENCIES.md, THIRD_PARTY_NOTICES.md, CHANGELOG.md, VERSION, LICENSE exist	NFR-22/23
.env.example exists and every key in it is referenced in config schema	NFR-1/2
docs/openapi.json exists and matches live schema (Cat 1/2)	FR-14 / FR-19
migrations/ has ≥ 1 file; schema_migrations referenced (Cat 1/2)	NFR-7
data/registry.json (Cat 1) or schema/trigger.schema.json (Cat 2) or data/calls.json design-source entries (Cat 3) exist	FR-1 / FR-1 / FR-9
out/ artifacts each contain dataset_sha256, model_sha256, code_version	NFR-14
audit_log chain verifies (audit verify exit 0)	NFR-19
.idea/, .junie/, docs/jetbrains-log.md present with tool: entry	evidence
assets/CREDITS.md covers every asset file (Cat 3)	FR-20
5.2 Makefile additions
makefile
enterprise:
	$(PYTHON) scripts/check_enterprise.py --root . --out $(OUT)

lint:
	ruff check src tests && ruff format --check src tests
	mypy --strict src/core src/service

coverage:
	pytest --cov=src/core --cov-fail-under=80

audit-verify:
	$(PYTHON) -m src.cli audit verify

backup:
	$(PYTHON) -m src.cli backup --out backups/

offline-bundle:
	$(PYTHON) -m src.cli bundle --out dist/offline/

gate: check-req lint coverage test demo provenance audit-verify enterprise check-log
	@echo "GATE PASSED — enterprise baseline satisfied"
.NET equivalents: dotnet format --verify-no-changes, dotnet test --collect:"XPlat Code Coverage" with a coverage threshold, dotnet publish in offline-bundle.

5.3 CI matrix
Job	Runs
lint	ruff / dotnet format, mypy / analyzers
test	unit + property, coverage gate
integration	adapter + service + SQLite migrations
contract	OpenAPI schema match (Cat 1/2)
golden	artifact byte-comparison
provenance	check_provenance.py
enterprise	check_enterprise.py
security	pip-audit / dotnet vulnerable, bandit / analyzers, gitleaks
package	Docker build + offline bundle / single-file publish
offline-smoke	run the packaged artifact with networking disabled, --smoke / make demo
6. Sequencing, risk, and what to demo
6.1 Build order (per project)
Foundation: NFR-1, 2, 3, 5, 6, 7 + FR data layer + migrations. Gate: service starts, /readyz green, checksum enforced.

Core: the deepened analytics FRs + property/determinism tests. Gate: determinism 100×, coverage ≥ 80%.

Service & contract: FastAPI/Rider host, OpenAPI, error envelope, tracing, health/metrics. Gate: contract test, load test within p95 budget.

Artifacts & audit: NFR-14 provenance block, hash-chained audit, audit verify. Gate: golden-file + audit chain.

UI: thin client, provenance-on-hover, a11y walkthrough, degradation. Gate: a11y checklist signed.

Hardening [EXT]: RBAC-lite, scheduling, import/export, i18n extraction, backup/restore, installer, telemetry.

Docs & video: ADRs, architecture, operations, methodology, 3-minute offline demo.

6.2 The three risks to manage
Scope risk. Three enterprise projects is a lot. Mitigation: the [CORE]/[EXT] split is the contract — do not let [EXT] block a gate, and do not let [CORE] grow. If time runs short, cut [EXT] features entirely rather than half-build them; a clean repo with fewer features beats a half-wired enterprise facade.

Drift risk. Enterprise vocabulary ("registry", "lifecycle", "audit") invites the agent to invent infrastructure. Mitigation: every NFR and FR above has a measurable acceptance; check_enterprise.py makes structural drift a failing exit code; the v1 anti-hallucination rules R1–R8 remain in force and are the first thing in .junie/guidelines.md.

Demo risk. A 3-minute video cannot show enterprise depth. Mitigation: the demo shows the [CORE] happy path with provenance visible on screen; the repo, CI badge, ADRs, and operations.md carry the enterprise story for judges who inspect the code.

6.3 What the 3-minute demo should actually show
Cold start of the packaged offline artifact (10 s) — proves NFR-13.

One core workflow end-to-end with a metric hover showing n=, dataset_id, model_sha256 (45 s) — proves R1 + NFR-14.

One INSUFFICIENT DATA case rendered as a badge (20 s) — proves R7.

make gate running green in a terminal, including provenance, audit-verify, enterprise (40 s) — proves the guardrails are real.

One audit verify walking the hash chain (20 s) — proves NFR-19.

Closing card: repo URL, CI badge, ADR count, coverage number (15 s).