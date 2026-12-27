# Enterprise Requirements v2

2. Document 1 — C9 RetakeLab v2 (Category 1: VAL/GC)
2.1 Scope elevation
Historical v1 MVP: single-bucket retake probability + threshold solver + eco rule + card export.
Approved product direction (2026-12-24): evidence-backed competitive intelligence across all permitted VALORANT competitions in the official Sky's The Limit 2026 GRID starter dataset. Cloud9 is one selectable team, not the application's scope.
V2 enterprise: a versioned data pipeline with integrity guarantees, a FastAPI service with typed contracts, a model registry with lifecycle, an RBAC-lite workspace with an audit trail, a caching layer with performance budgets, and a reproducible offline bundle.

2.2 Non-goals (preserved where not superseded by this scope update)
Draft tools · pre-plant placement heatmaps · live in-game tracking · VOD/CV analysis · full-round win probability · generic scouting unrelated to the specified VALORANT competition intelligence · deep learning · runtime retraining.

2.3 Data layer (new)
ID	Requirement	Acceptance	Tier
FR-1	Dataset registry	`data/registry.json` lists code-owned fixture `Dataset` records with the NFR-6 header block. The `GridAdapter` discovers raw per-series inputs through `val/series.csv` and verifies file hashes/status through the local SQLite `grid_series_registry`; normalized `Dataset` outputs created later must satisfy NFR-6. All GRID-derived state is local-only, never Git.	CORE
FR-2	Schema validation	RoundRecord pydantic model with extra="forbid". Invalid fixture row → DataIntegrityError with row index and field, not a silent skip.	CORE
FR-3	Incremental ingest CLI	`python -m src.cli ingest --source fixture --dataset-id X` validates, hashes, registers, and audits a fixture. `ingest --source grid` processes every series dynamically from the configured index, keys status by GRID `series_id`, and uses per-series content hashes for idempotency; `--dataset-id` applies only to fixture or later normalized datasets. Identical source content is a no-op.	CORE
FR-4	Migration runner	migrations/0001_init.sql creates rounds, buy_records, dataset_registry, audit_log, schema_migrations. Applied on service start; re-run is idempotent.	CORE
Registry clarification for FR-1/NFR-6/NFR-25 (approved 2026-12-24): the tracked `data/registry.json` contains only code-owned fixture `Dataset` records. Raw GRID series use the separate local SQLite `grid_series_registry`, keyed by `title='val'` and `series_id`, with compressed-source hashes and processing/exclusion state. NFR-6 dataset headers apply when normalized `Dataset` records are produced later; a raw feed SHA is not an NFR-6 dataset checksum.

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
FR-13	FastAPI service	Endpoints: GET /healthz, GET /readyz, GET /metrics, GET /opponents, POST /retake/evaluate, POST /eco/advise, GET /cards/{opponent_id}, and the approved FR-34-only POST /segments/filter. Request/response models are pydantic with extra="forbid".	CORE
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

2.9 VALORANT-wide intelligence scope (approved 2026-12-24)

The product covers all permitted VALORANT competitions represented by the official Sky's The Limit 2026 GRID starter dataset, not only Cloud9. The source repository is external to this application and is selected with `STL_DATA_DIR`; the application must not copy source or derived data into Git. The user's initial inventory expectation is 857 series and 2,081 games; these are observations for the initial source snapshot, not limits or hardcoded acceptance constants.

| ID | Requirement | Acceptance | Tier |
|---|---|---|---|
| NFR-25 | Licensed source isolation | Read the starter repository from `STL_DATA_DIR`; never commit original/decompressed feeds, copied metadata, derived datasets, GRID-derived registry state, or caches. The tracked registry may contain only code-owned fixture entries; GRID-derived state is local-only under ignored runtime storage. Synthetic test data is explicitly marked and contains no copied GRID records. All use remains subject to the upstream license. | CORE |
| FR-28 | Dynamic series discovery | Treat `val/series.csv` as the authoritative index. Discover every row dynamically, resolve its feed and optional ability supplement from the row, preserve its GRID `series_id`, and discover new rows without code changes. Do not hardcode series IDs or filter to Cloud9. Record initial inventory counts for visibility only; never use them as limits. | CORE |
| FR-29 | Metadata identity resolution | Use available `meta/` tables to resolve teams, players, tournaments, maps, and agents while preserving GRID IDs. Competition, region, stage, season, patch, and side dimensions are exposed only when supported by source metadata/events; unavailable dimensions are explicit, never inferred. | CORE |
| FR-30 | Eligibility and completeness | Consult `meta/games.csv` `session_valid` for result eligibility; track series/game/session completeness and exclusion reasons. Invalid or incomplete sessions do not contribute to result metrics. Missing values remain distinct from zero, and no invalid record is silently discarded. | CORE |
| FR-31 | Streaming source ingestion | Stream each compressed event feed and optional supplement from `STL_DATA_DIR`; process bounded records/sessions rather than loading or materializing the full uncompressed corpus. Validate paths remain within the configured source root and verify content before use. | CORE |
| FR-32 | Event reconstruction | Process each feed session independently, respect per-session sequence resets, merge partial state correctly, and handle explicit reversals and rolled-back games. Missing fields in partial state are not deletions. Unresolvable or incomplete state is excluded with a recorded reason, not guessed. | CORE |
| FR-33 | Feature availability and provenance | Maintain a field-to-feature mapping for every emitted metric, including eligibility rules and numerator/denominator. Every metric carries its support `n` and source dataset/series/game/session/event provenance. Unsupported or missing fields are not replaced with zero or estimated values. | CORE |
| FR-34 | Competition segmentation | Build source-resolved segment records and support filters for event/competition, tournament, region, stage, season, team, player, series, map, agent, patch, and attack/defense side where source data supports them. The strict `POST /segments/filter` contract returns matching segment context, applied filters, and per-dimension availability; unsupported dimensions are reported as unavailable and are not silently applied. A request containing only unavailable dimensions returns no segment rows rather than an unfiltered listing. The UI provides controls for this filter contract without implementing broader FR-40 browsing. Filters preserve context and stable GRID IDs. | CORE |
| FR-35 | Team and round intelligence | Calculate team win/map results, attack/defense performance, round conversion, pistol-round performance, and economy/eco performance only when source fields support a documented formula and eligible denominator. Every result shows `n` and provenance; missing inputs remain unavailable. | CORE |
| FR-36 | Player and agent intelligence | Calculate kills, deaths, assists, agent selection/performance, and plant/defuse metrics only where the source provides the required events and identities. Every metric has a documented definition, support `n`, and provenance; unsupported metrics are not emitted as zero. | CORE |
| FR-37 | Ability intelligence | Ingest the optional VALORANT ability supplement and join only by `grid_event_id` to the corresponding GRID event ID. Report ability selection, frequency, timing, cast location, aim, and velocity only where source fields exist; preserve unmatched/missing counts and do not infer landing locations. | CORE |
| FR-38 | Contextual benchmarks | Provide team-to-team, player-to-player, and competition benchmarks with comparison context and sample size visible for each side. Small samples are not described as established patterns; comparisons do not imply causation. | CORE |
| FR-39 | Evidence-backed coaching | Each recommendation includes the weakness/opportunity, supporting source evidence, team/player/competition context, `n`, confidence/evidence quality, an action, and a measurable outcome. Recommendations are correlational, not causal. Evidence with `n < 30` is explicitly low-confidence; other metric-specific thresholds require approval before use. | CORE |
| FR-40 | Competition-wide exploration | Users can start with any permitted competition and browse competitions, regions, events, teams, players, series, maps, and cross-competition benchmarks. Cloud9 is one selectable team, never a default data restriction. | CORE |
| FR-41 | Incremental ingestion and cache | Re-ingesting unchanged source content is a no-op; changed series are identified by content hash and refreshed without duplicating records. Any cache is content-addressed, local-only, invalidated on source changes, and covered by repeatability tests. | CORE |

Eligibility interpretation: `grid_series_registry.ingest_status` describes the raw event-feed ingestion state; `grid_game_sessions.eligible` describes the `session_valid`/`finished` result eligibility. A missing event feed does not rewrite a metadata-eligible game session as invalid. No metric may aggregate a session until its source fields and denominator are supported by the relevant metric requirement.

Data-derived integration tests use the external `STL_DATA_DIR` source only when it is available and permitted. Committed representative fixtures must be synthetic, visibly labeled, and use fictional identities; never copy upstream rows or metadata into tests. Before implementing a metric, document its exact source fields, definition, denominator, eligibility, and missing-data behavior. The starter repository's `AGENTS.md` is authoritative for safe feed inspection and streaming; do not decompress the full corpus.

API scope stop: Owner approval on 2026-12-25 amends FR-13 with only `POST /segments/filter` for FR-34's source-backed filter operation; it does not authorize general listing or browsing endpoints. FR-40's competition-wide exploration still needs service contracts for competitions, teams, players, series, maps, and benchmarks. Do not add those routes until FR-13 is separately amended with an explicitly approved list; FR-40 service-backed exploration remains blocked.

Registry/CLI interpretation (approved 2026-12-24): `ingest --source grid` processes all index rows and uses GRID `series_id` as the raw-source key; `--dataset-id` remains for fixtures and future normalized datasets. The SQLite `grid_series_registry` verifies raw per-series content hashes/status. NFR-6 applies to normalized `Dataset` records when they are created after Core reconstruction; raw feed hashes are not represented as NFR-6 headers.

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
6.1 Build order (updated for the approved VALORANT-wide scope)
Foundation: NFR-1, 2, 3, 5, 6, 7, 25; FR-1–4 and FR-28–31 (external source configuration, full series discovery, metadata identity, eligibility, streaming ingest, incremental refresh, migrations). Gate: source root is validated; every index row is discovered without hardcoded counts/IDs; raw per-series source hashes/status and invalid/incomplete sessions are recorded locally; fixture/normalized `Dataset` NFR-6 headers are verified without pretending raw feeds are normalized datasets. The upstream dataset itself is not copied into Git. Per owner approval on 2026-12-23, Foundation `/readyz` readiness covers configuration, migrations, and the verified fixture/normalized dataset; the model check remains explicitly `not_implemented` until FR-7/8. Do not claim model readiness early.

Core reconstruction and features: FR-32–33. Gate: multi-session ordering, partial-state merge, reversals, rollback, missing-vs-zero, and source provenance are covered by offline synthetic tests and permitted external-source checks.

Approved FR-34 exception (2026-12-25): after FR-32–33, complete FR-34 source projection, the narrow `POST /segments/filter` service contract, and its UI controls before FR-35–39 and before the broader Service & contract and UI phases. This exception does not authorize other FR-13, FR-23–26, or FR-40 functionality.

Core analytics and model registry: existing FR-5–11 and FR-35–37. Gate: only verified source-supported metrics are produced with denominators, `n`, context, and provenance; determinism 100× and `src/core` coverage ≥ 80%.

Coaching and benchmarking: FR-38–39. Gate: every comparison/recommendation is evidence-backed, context-qualified, sample-size labeled, and non-causal; unresolved metric-specific confidence thresholds block those recommendations.

Service & contract: FR-13–18 and filter contracts from FR-34/40. Gate: only approved routes, strict schemas, request tracing, and load budget tests pass.

Artifacts & audit: NFR-14 and NFR-19; FR-20–21. Gate: complete provenance, byte-identical exports, and verified audit chain.

UI: FR-23–26 and FR-40; NFR-11. Gate: competition-wide selection, metric provenance, keyboard/a11y walkthrough, and degradation behavior verified.

Hardening [EXT]: only explicitly tagged EXT requirements after every CORE gate passes; EXT must not block CORE.

Docs & video: update architecture, operations, methodology, provenance, accepted ADRs, and the offline demo only from verified implementation evidence.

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