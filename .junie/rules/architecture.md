# Architecture rules
- Follow the fixed v2 stack and the approved project requirements.
- Keep domain computations pure in `src/core/`.
- Keep file, database, GRID, and other external I/O in adapters or service boundaries.
- Do not introduce another datastore, framework, external identity provider, endpoint, or deployable unless explicitly allowed by a requirement.
- Record accepted architecture choices as ADRs before implementing material changes.
