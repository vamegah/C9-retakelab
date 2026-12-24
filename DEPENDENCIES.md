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

## Development dependencies

Direct test and quality tools are pinned in `requirements-dev.in`; `requirements-dev.txt` pins the complete resolved development environment. Current direct pins are `bandit==1.9.4`, `hypothesis==6.177.3`, `mypy==2.5.0`, `pip-audit==2.10.1`, `pytest==9.2.0`, `pytest-cov==7.1.0`, and `ruff==0.17.8`.

## Vulnerability scans

- Scan date: `2026-12-23`.
- Runtime command: `.\.venv\Scripts\pip-audit.exe -r requirements.txt` — exit 0, `No known vulnerabilities found`.
- Development command: `.\.venv\Scripts\pip-audit.exe -r requirements-dev.txt` — exit 0, `No known vulnerabilities found`.
- These results apply to the exact lock files above on the scan date; re-scan after dependency changes. They are not a claim that the complete NFR-22 dependency/license/notices requirement is finished.
