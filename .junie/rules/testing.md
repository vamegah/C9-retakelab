# Testing rules
- Tests must run offline and use fixtures/fakes by default.
- Implement unit, integration, contract, golden-file, and property-based coverage as specified.
- Target at least 80% line coverage for `src/core`.
- Run determinism checks 100 times where required.
- Never weaken/delete tests to obtain a green result.
- Report exact commands and real output; no fabricated pass claims.
