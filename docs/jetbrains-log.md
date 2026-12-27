# JetBrains Evidence Log

| Date UTC | IDE | Tool/session | Task / requirement IDs | Files changed | Commands run | Actual result |
|---|---|---|---|---|---|---|
| 2026-12-24 | Not captured | Junie agent session | Foundation NFR-1, NFR-2, NFR-3, NFR-5, NFR-6, NFR-7; FR-1–FR-4; CI/tooling | Commit `b9a92c3` (29 files; service, fixture, tests, checker, CI) | See exact PowerShell command list below. | Local: 300 passed, 100% `src/core` coverage; static/security/data checks passed, both dependency audits reported no known vulnerabilities; default CLI ingest returned `noop` for the verified 1,200-row synthetic fixture. GitHub CI: security and all four Ubuntu/Windows × Python 3.11/3.12 jobs passed. Local `make`, gitleaks, and actionlint were unavailable; gitleaks passed in CI. Non-blocking Node.js 20 deprecation annotations were reported for the configured GitHub Actions. |
| 2026-12-26 | Not captured | Junie agent session | FR-35–37 per-series metric components | `src/core/{team_metrics,player_metrics,ability_metrics,metric_provenance,metric_vectors}.py`, `src/adapter/{competitive_metrics,ability_supplements}.py`, corresponding unit/property/integration tests, `docs/{architecture,provenance,implementation-status}.md`, this log, and the delivery plan | Full pytest suite with coverage; Ruff check/format; strict mypy; enterprise checker; Bandit; runtime and development `pip-audit`. | Final suite: 459 passed in 170.51s, 88.32% `src/core` coverage; one eligible dynamic source series and supplement verified. Ruff, strict typing, structural, Bandit, and dependency checks passed. Gitleaks unavailable locally. No all-series metric run, API/UI integration, or FR-38–39 implementation is claimed. |

The IDE was not identified by this session. Record actual IDE and Junie/Air sessions only; never infer or fabricate IDE evidence.

Commands run from the repository root (local Python executable: `.\.venv\Scripts\python.exe`):

- `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider -W error::ResourceWarning --cov=src/core --cov-fail-under=80` — 300 passed; 100% `src/core` line coverage.
- `.\.venv\Scripts\python.exe -m ruff check src tests scripts/check_enterprise.py scripts/generate_synthetic_fixture.py` — all checks passed.
- `.\.venv\Scripts\python.exe -m ruff format --check src tests scripts/check_enterprise.py scripts/generate_synthetic_fixture.py` — 56 files already formatted.
- `.\.venv\Scripts\python.exe -m mypy --strict src/core src/service` — no issues in 14 source files.
- `.\.venv\Scripts\python.exe scripts/check_enterprise.py --root .` — Foundation checks passed; later checks listed as pending.
- `.\.venv\Scripts\python.exe -m bandit -q -r src` — exit 0.
- `.\.venv\Scripts\pip-audit.exe -r requirements.txt` and `.\.venv\Scripts\pip-audit.exe -r requirements-dev.txt` — both reported `No known vulnerabilities found`.
- `.\.venv\Scripts\python.exe scripts/generate_synthetic_fixture.py --check` — fixture matches generator output.
- `.\.venv\Scripts\python.exe -m src.cli ingest --source fixture --dataset-id retakelab-synthetic-v1` — exit 0, status `noop`, row_count 1200, synthetic true.
- `gh run watch 51608812483 --exit-status` — exit 0; security and four quality matrix jobs passed.
- `& '.\.venv\Scripts\python.exe' '-m' 'pytest' '-q' '-p' 'no:cacheprovider' '-W' 'error::ResourceWarning' '--cov=src/core' '--cov-report=term' '--cov-fail-under=80'` — final rerun: 459 passed in 170.51s; 88.32% `src/core` coverage (1,236 statements).
- `& '.\.venv\Scripts\python.exe' '-m' 'ruff' 'check' 'src' 'tests' 'scripts\check_enterprise.py' 'scripts\generate_synthetic_fixture.py'` — all checks passed.
- `& '.\.venv\Scripts\python.exe' '-m' 'ruff' 'format' '--check' 'src' 'tests' 'scripts\check_enterprise.py' 'scripts\generate_synthetic_fixture.py'` — 99 files already formatted.
- `& '.\.venv\Scripts\python.exe' '-m' 'mypy' '--strict' 'src\core' 'src\service' 'src\adapter'` — no issues in 41 source files.
- `& '.\.venv\Scripts\python.exe' 'scripts\check_enterprise.py' '--root' '.'` — Foundation checks passed; FR-32–41 remain outside this checker's evaluation scope.
- `& '.\.venv\Scripts\python.exe' '-m' 'bandit' '-q' '-r' 'src'` — exit 0.
- `& '.\.venv\Scripts\pip-audit.exe' '-r' 'requirements.txt'` and `& '.\.venv\Scripts\pip-audit.exe' '-r' 'requirements-dev.txt'` — both reported `No known vulnerabilities found`.
- One full-suite run had a `/readyz` startup timeout; the isolated test passed in 7.94s, and a later sequential full suite passed. Local `gitleaks` was unavailable; no local secret-scan pass is claimed.
