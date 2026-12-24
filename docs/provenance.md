# Provenance

## Dataset provenance implemented in Foundation

`data/fixtures/rounds_sample.json` is visibly labeled **SYNTHETIC** in its header and every round. The header records `dataset_id`, `schema_version`, `sha256`, `row_count`, `synthetic`, and UTC `created_at`; it also includes a human-readable `source` identifying the generator and design seed. `data/registry.json` stores and verifies the same header.

The dataset checksum is SHA-256 over canonical JSON of the validated `RoundRecord` and `BuyRecord` values, with each collection sorted by `round_id`. The header is excluded to avoid a self-referential hash. Canonical JSON sorts object keys, uses compact separators, encodes UTF-8, preserves non-ASCII characters, and rejects NaN/infinity. File whitespace, key order, row order, and line endings therefore do not change the checksum. These rules are implemented in `src/core/hashing.py` and `src/core/datasets.py` and covered by unit/property tests, including 100-run determinism checks.

The checksum detects record/header mismatch; it is not a digital signature and does not prove who authored a dataset. The synthetic fixture contains design-generated labels and is not evidence of real match outcomes or predictive performance.

## Audit chain

Audit entries include timestamp, actor, action, target, dataset/model references, outcome, `prev_hash`, and `hash`. The first entry links to 64 zeroes; each hash is SHA-256 of canonical JSON of the entry fields including the previous hash. SQLite triggers prevent updates and deletes. The pure verifier and persistence tests cover tampering, deletion, and ordering. The `audit verify` CLI command and full model/export/session audit coverage are not implemented yet.

## Export provenance not yet implemented

There are no model or export artifacts in Foundation. No claim is made for NFR-14's six-field export block (`dataset_id`, `dataset_sha256`, `model_sha256`, `parameters_sha256`, `code_version`, `generated_at` UTC), byte-identical artifact re-derivation, or card hashing. `scripts/check_provenance.py` remains an unimplemented later-phase checker; it was not run as a passing gate. Before implementing exports, timestamp reuse/canonicalization and the non-self-referential `card_sha256` definition still require approval.
