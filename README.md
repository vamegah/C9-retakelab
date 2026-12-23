# C9 RetakeLab

Post-plant retake viability, utility threshold solving, eco conservation, opponent profiling, and reproducible coach-card exports.

## Project status
This is an updated v2 JetBrains governance and implementation scaffold. It is not a completed application. Do not infer that features, datasets, APIs, tests, packaging, or demos already exist.

## Fixed stack
Python 3.11+, FastAPI service + Streamlit thin client, SQLite + JSON artifacts; pytest, hypothesis, locust.

## IDE
PyCharm Professional

## Requirement authority
- `docs/requirements/00-shared-contract.md` — byte-identical v2 shared contract.
- `docs/requirements/project-v2.md` — current project-specific v2 requirements.
- `docs/requirements/project-v1-baseline.md` — preserved v1 details, applicable only where v2 does not supersede them.
- `AGENTS.md` and `.junie/guidelines.md` — mandatory agent rules.

## First run
1. Open this repository in PyCharm Professional.
2. Confirm `.junie/guidelines.md` is loaded by Junie and Air.
3. Read `docs/JETBRAINS_FIRST_TASK.md`.
4. Ask the agent for discovery and a requirement-to-test plan only.
5. Review and approve one CORE slice at a time.

## Gates
Run `make gate` only after the gate targets have been implemented. A scaffold does not pass the gate by default.
