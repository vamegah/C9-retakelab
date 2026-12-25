# C9 RetakeLab

RetakeLab is intended to provide evidence-backed competitive intelligence across all permitted VALORANT competitions in the official Sky's The Limit 2026 GRID starter dataset. Cloud9 is one selectable team, not the application's scope. Analytics, coaching recommendations, and user interfaces are not implemented yet.

## Project status
The Foundation implementation is present: validated configuration, structured logs, SQLite migrations, a registry-verified synthetic fixture, an ingest CLI, and a FastAPI service exposing only `GET /readyz`. FR-28–31 discovery, metadata, eligibility, and streaming utilities are wired to the all-series `ingest --source grid` path and local SQLite registry. The configured sparse source checkout has no compressed event feeds, so real-feed decoding and full source ingestion remain unverified; synthetic streaming tests pass. Normalized GRID datasets, round reconstruction, analytics, coaching, API filters, Streamlit UI, and artifact export are not available. See `docs/implementation-status.md`.

The bundled 1,200-round fixture is explicitly **SYNTHETIC** and is not match data. Do not use it to claim empirical performance or model metrics. Keep the official starter repository outside this repository; never commit original feeds, copied metadata, derived data, or caches.

## Fixed stack
Python 3.11+, FastAPI, SQLite + JSON; pytest and Hypothesis. Streamlit and load-testing functionality are planned, not currently implemented.

## Quick start

From the repository root, create a virtual environment and install the pinned runtime dependencies.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m src.cli ingest --source fixture --dataset-id retakelab-synthetic-v1
.\.venv\Scripts\python.exe -m src.cli serve
```

On POSIX systems, use `.venv/bin/python` in place of `.\.venv\Scripts\python.exe`. Open `http://127.0.0.1:8000/readyz` to inspect readiness; press `Ctrl+C` to stop the server. The default bind address is loopback. The service has no authentication and must not be exposed to an untrusted network.

Ingest validates the fixture schema and checksum, stores it in the configured SQLite database, and verifies its registry entry. Repeating the same command is an idempotent no-op. Configuration precedence is defaults → YAML → `C9_*` environment → supplied CLI flags; secrets belong only in the environment. Future GRID dataset support will read the external repository via `STL_DATA_DIR`; that path and feed ingestion are not implemented yet. See `docs/operations.md`.

## Local checks

```powershell
python scripts/check_enterprise.py --root .
python -m ruff check src tests scripts/check_enterprise.py scripts/generate_synthetic_fixture.py
python -m ruff format --check src tests scripts/check_enterprise.py scripts/generate_synthetic_fixture.py
python -m mypy --strict src/core src/service
python -m pytest -q -p no:cacheprovider --cov=src/core --cov-fail-under=80
```

The enterprise checker reports later requirements as pending; a successful Foundation check is not full project acceptance. GitHub Actions also runs the security scans and OS/Python matrix.

## Requirement authority
- `docs/requirements/00-shared-contract.md` — byte-identical v2 shared contract.
- `docs/requirements/project-v2.md` — current project-specific v2 requirements.
- `docs/requirements/project-v1-baseline.md` — preserved v1 details, applicable only where v2 does not supersede them.
- `AGENTS.md` and `.junie/guidelines.md` — mandatory agent rules.
