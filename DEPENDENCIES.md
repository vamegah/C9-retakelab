# Dependency Register — C9 RetakeLab

## Runtime dependencies

Python support remains 3.11+ as specified by the project stack. Direct runtime requirements are in `requirements.in`; `requirements.txt` pins the resolved runtime dependency closure.

| Package | Version | Direct/transitive | Purpose / requirement | License | Approval |
|---|---:|---|---|---|---|
| `annotated-doc` | `0.0.7` | Transitive (`fastapi`) | FastAPI endpoint documentation metadata; FR-13. | MIT | Foundation plan approval |
| `annotated-types` | `0.8.0` | Transitive (`pydantic`) | Pydantic annotated field constraints; FR-2. | MIT | Foundation plan approval |
| `anyio` | `4.16.0` | Transitive (`fastapi`, `starlette`) | Async runtime used by the ASGI stack; FR-13. | MIT | Foundation plan approval |
| `click` | `8.5.1` | Transitive (`uvicorn`) | Uvicorn command-line support; FR-13. | BSD-3-Clause | Foundation plan approval |
| `fastapi` | `0.168.4` | Direct | Foundation HTTP service and typed routes; FR-13. | MIT | Foundation plan approval |
| `h11` | `0.16.0` | Transitive (`uvicorn`) | HTTP/1.1 server protocol; FR-13. | MIT | Foundation plan approval |
| `idna` | `3.22` | Transitive (`anyio`) | IDN support for the ASGI networking stack; FR-13. | BSD-3-Clause | Foundation plan approval |
| `opentelemetry-api` | `1.46.2` | Transitive (`fastapi`) | FastAPI runtime API dependency; FR-13. | Apache-2.0 | Foundation plan approval |
| `pydantic` | `2.14.2` | Direct | Validated configuration and strict request/record models; NFR-1, FR-2, FR-13. | MIT | Foundation plan approval |
| `pydantic-core` | `2.50.2` | Transitive (`pydantic`) | Pydantic validation/serialization engine; NFR-1, FR-2. | MIT | Foundation plan approval |
| `pydantic-settings` | `2.16.4` | Direct | Environment/YAML-backed validated settings; NFR-1, NFR-2. | MIT | Foundation plan approval |
| `python-dotenv` | `1.2.4` | Transitive (`pydantic-settings`) | `.env` parsing support for settings; NFR-1, NFR-2. | BSD-3-Clause | Foundation plan approval |
| `PyYAML` | `6.0.5` | Direct | YAML configuration parsing; NFR-1. | MIT | Foundation plan approval |
| `starlette` | `1.11.2` | Transitive (`fastapi`) | ASGI request/response implementation; FR-13. | BSD-3-Clause | Foundation plan approval |
| `typing-extensions` | `4.16.0` | Transitive (`fastapi`, `pydantic`) | Backported typing interfaces used by runtime dependencies; NFR-1, FR-2, FR-13. | PSF-2.0 | Foundation plan approval |
| `typing-inspection` | `0.4.5` | Transitive (`fastapi`, `pydantic`) | Runtime typing introspection used by validation dependencies; FR-2. | MIT | Foundation plan approval |
| `uvicorn` | `0.58.0` | Direct | Run the ASGI service; FR-13. | BSD-3-Clause | Foundation plan approval |
| `zstandard` | `0.26.0` | Direct | Stream-decompress the external GRID `.jsonl.zst` feeds without loading the complete corpus; FR-31. | BSD-3-Clause | User-approved 2026-12-24 |

## Development dependencies

Direct test and quality tools are pinned in `requirements-dev.in`; `requirements-dev.txt` pins the complete resolved development environment. Current direct pins are `bandit==1.9.4`, `hypothesis==6.177.3`, `mypy==2.5.0`, `pip-audit==2.10.1`, `pytest==9.2.0`, `pytest-cov==7.1.0`, and `ruff==0.17.8`.

## Vulnerability scans

- Scan date: `2026-12-23`.
- Runtime command: `.\.venv\Scripts\pip-audit.exe -r requirements.txt` — exit 0, `No known vulnerabilities found`.
- Development command: `.\.venv\Scripts\pip-audit.exe -r requirements-dev.txt` — exit 0, `No known vulnerabilities found`.
- These results apply to the exact lock files above on the scan date; re-scan after dependency changes. They are not a claim that the complete NFR-22 dependency/license/notices requirement is finished.

### Updated scan after adding `zstandard==0.26.0` — 2026-12-24

- Runtime: `& '.\.venv\Scripts\pip-audit.exe' '-r' 'requirements.txt'` — exit 0, `No known vulnerabilities found`.
- Development: `& '.\.venv\Scripts\pip-audit.exe' '-r' 'requirements-dev.txt'` — exit 0, `No known vulnerabilities found`.
- Upstream evidence: [0.26.0 release notes](https://python-zstandard.readthedocs.io/en/0.26.0/news.html) state Python 3.11+ support and bundled zstd 1.6.0; [upstream license](https://github.com/indygreg/python-zstandard/blob/0.26.0/LICENSE) is BSD-3-Clause. The linked upstream notes put bundled zstd outside CVE-2026-124851's affected 1.5.1–1.5.7 range.
- This scan is for the exact updated lock files, not a claim that NFR-22's complete notices-generation requirement is finished.

### Security reassessment — CVE-2026-137940 — 2026-12-26

- Current runtime scan: `& '.\.venv\Scripts\pip-audit.exe' '-r' 'requirements.txt'` — exit 0, `No known vulnerabilities found`.
- Current development scan: `& '.\.venv\Scripts\pip-audit.exe' '-r' 'requirements-dev.txt'` — exit 0, `No known vulnerabilities found`.
- These are scans of the existing pinned dependency closures only. Neither file includes Streamlit or Pillow; they do not clear the proposed FR-34 UI dependency.
- Candidate-only, non-installing resolver check: `pip install --dry-run --ignore-installed --no-cache-dir streamlit==1.69.0` selected `pillow==13.0.0` under Streamlit's mandatory `pillow>=9.2.0,<14` constraint. The current GHSA-rr9w-vmjp-9cg9 / CVE-2026-137940 advisory marks `pillow<=13.0.0` affected and lists no fixed version. No candidate was added, installed, or reported as security-approved.
- The detailed reachability, upstream patch status, and resolution criteria are in [docs/security/CVE-2026-137940.md](docs/security/CVE-2026-137940.md). Keep the FR-34 UI dependency gate blocked until its reassessment criteria pass.

### Security reassessment — CVE-2026-137940 — 2026-12-28

- Runtime: `& '.\.venv\Scripts\pip-audit.exe' '-r' 'requirements.txt'` — exit 0, `No known vulnerabilities found`.
- Development: `& '.\.venv\Scripts\pip-audit.exe' '-r' 'requirements-dev.txt'` — exit 0, `No known vulnerabilities found`.
- Official PyPI metadata still reports Pillow `13.0.0` as latest; the GitHub Advisory API still marks `<=13.0.0` affected and supplies no first fixed version. Streamlit `1.69.0` still requires `pillow>=9.2.0,<14`.
- Neither Streamlit nor Pillow is installed or listed in the current dependency manifests. No dependency update is supported; the candidate UI/Step 25 gate remains blocked. Evidence and URLs: [CVE reassessment](docs/security/CVE-2026-137940.md).

### Security reassessment — CVE-2026-137940 — 2027-01-01

- Official PyPI and GitHub Advisory API checks still show Pillow `13.0.0` as latest, affected through `13.0.0`, and no first fixed version. Official latest Streamlit metadata reports `1.69.0` with `pillow>=9.2.0,<14`.
- Runtime: `& '.\.venv\Scripts\pip-audit.exe' '-r' 'requirements.txt'` — exit 0, `No known vulnerabilities found`.
- Development: `& '.\.venv\Scripts\pip-audit.exe' '-r' 'requirements-dev.txt'` — exit 0, `No known vulnerabilities found`.
- These scans cover existing manifests only; neither includes Streamlit or Pillow. No dependency update is supported, and the planned UI/Step 25 gate remains blocked. See the [detailed reassessment](docs/security/CVE-2026-137940.md).
