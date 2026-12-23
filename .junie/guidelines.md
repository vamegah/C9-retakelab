# PROJECT AI GOVERNANCE — READ BEFORE EVERY TASK

## Authority and precedence
1. The v2 shared contract in `docs/requirements/00-shared-contract.md` is mandatory.
2. The project-specific v2 requirements in `docs/requirements/project-v2.md` supersede conflicting v1 details.
3. The preserved v1 project baseline in `docs/requirements/project-v1-baseline.md` remains applicable only where v2 does not replace or contradict it.
4. Approved ADRs and actual code describe decisions and implementation, but cannot silently override requirements.

## Anti-hallucination rules
- Implement only requirements with an explicit NFR-/FR- identifier.
- Respect all Non-Goals. No scope expansion, even if an idea seems useful.
- Never invent data, GRID endpoints, fields, auth flows, APIs, model metrics, sample sizes, test results, or implementation status.
- Every displayed/exported numeric metric must trace to dataset_id and n; exported artifacts must carry the complete NFR-14 provenance block.
- Synthetic/placeholder data must be marked synthetic and visibly labeled SYNTHETIC.
- Design constants must be in `data/parameters.json` with source="design" and rationale.
- Insufficient support must render literal `INSUFFICIENT DATA`; never guess, interpolate, or extrapolate.
- Verify external API contracts against official documentation before coding. Record URL, date, version, and exact evidence.
- Do not add runtime dependencies without updating DEPENDENCIES.md with version, purpose, license, and CVE scan date.
- Do not claim a feature, test, performance target, offline guarantee, or compliance property is complete without execution evidence.

## Mandatory task workflow
1. Read `AGENTS.md`, `.junie/guidelines.md`, the shared contract, project v2 requirements, relevant v1 baseline, status, and ADRs.
2. Inspect actual code, fixtures, and tests before proposing changes.
3. Identify exact requirement IDs, files, interfaces, data changes, risks, and tests.
4. Work in one small requirement-sized slice. CORE takes precedence over EXT.
5. Present the plan and wait for approval before broad, destructive, schema, API, security, or dependency changes.
6. Implement the smallest approved change.
7. Run tests, lint, type checks, coverage, and relevant offline checks; report exact commands and actual results.
8. Inspect the complete Git diff for scope drift.
9. Update status, provenance, methodology, operations, ADRs, and JetBrains evidence only with verified facts.

## Stop conditions
Stop and ask when requirements conflict, source data is missing, a GRID contract is unverified, a dependency needs adding, a security boundary changes, or acceptance criteria cannot be met honestly.

## Tier discipline
[CORE] is required to ship and demo. [EXT] must be implemented with tests only if time and gates permit; it must not block CORE. Do not expand CORE or half-build EXT.
