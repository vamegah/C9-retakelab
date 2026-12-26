# Provenance

## Dataset provenance implemented in Foundation

`data/fixtures/rounds_sample.json` is visibly labeled **SYNTHETIC** in its header and every round. The header records `dataset_id`, `schema_version`, `sha256`, `row_count`, `synthetic`, and UTC `created_at`; it also includes a human-readable `source` identifying the generator and design seed. `data/registry.json` stores and verifies the same header.

The dataset checksum is SHA-256 over canonical JSON of the validated `RoundRecord` and `BuyRecord` values, with each collection sorted by `round_id`. The header is excluded to avoid a self-referential hash. Canonical JSON sorts object keys, uses compact separators, encodes UTF-8, preserves non-ASCII characters, and rejects NaN/infinity. File whitespace, key order, row order, and line endings therefore do not change the checksum. These rules are implemented in `src/core/hashing.py` and `src/core/datasets.py` and covered by unit/property tests, including 100-run determinism checks.

The checksum detects record/header mismatch; it is not a digital signature and does not prove who authored a dataset. The synthetic fixture contains design-generated labels and is not evidence of real match outcomes or predictive performance.

## GRID reconstruction and feature evidence (FR-32–33)

`src/core/reconstruction.py` consumes one series feed as an iterator and yields independent feed-session results without mutating its input envelopes. A `grid-started-feed` boundary starts a new session and resets sequence checking; state and event identity are never carried between sessions. Partial `seriesState` and `seriesStateDelta` objects merge recursively, and arrays of objects merge by stable `id`. Missing fields are preserved, explicit values such as zero are applied, and partial object arrays without usable IDs invalidate the current state instead of guessing. Actor/target `stateDelta` values are applied only when the referenced entity ID resolves uniquely.

The reconstruction result retains every session event ID and a separate `state_event_ids` lineage for the current full snapshot plus successfully merged partial updates. A reversal is accepted only when its `revertedEventId` identifies a prior event with matching actor/action/target identity in that session. Reversing `series-started-game` records the rolled-back game ID. Since the implementation does not replay an arbitrary event history backward, a valid reversal invalidates the current state and its lineage until another full snapshot arrives; unresolved, mismatched, duplicate, or unmergeable changes remain unavailable with a reason. Known rolled-back game IDs are removed from later full snapshots. No state is inferred across session boundaries.

`src/core/features.py` defines a generic `FeatureMapping` with exact source-field names, eligibility rule, numerator/denominator fields, and a declared support unit. Samples supply values keyed by those fields; undeclared fields are rejected, ineligible samples and samples missing either mapped value are excluded, and an explicit numeric zero remains a value. `FeatureSummary` contains summed numerator and denominator inputs, `support_n` as the count of distinct declared support IDs, the mapping, and provenance (`dataset_id`, `dataset_sha256`, series, game, session, and source event IDs). This contract does not invent a ratio or any domain metric formula: no competitive performance metric was emitted in the FR-32–33 slice, and no all-series reconstruction run was performed.

## Competition segmentation evidence (FR-34)

The source schema evidence is the official starter repository README at `https://github.com/cloud9esports/stl-hackathon-2026-grid-starter`, reviewed at commit `af2355877299e99b27e247951415e6fb5a40fc82` on 2026-12-25, together with the validated index and metadata field contracts in `src/adapter/series_index.py` and `src/adapter/metadata.py`. The index exposes series ID, event, stage, scheduled start, and team display text. Metadata exposes tournament-stage IDs, parent event IDs, game/map/patch/team/side values, and roster player/character IDs. It does not expose an explicit region or season field, and the map value is a name rather than a GRID map ID.

`src/core/filters.py` provides pure exact-value filters over source-resolved `CompetitionSegment` records. It preserves the input records and their GRID IDs/context, reports each dimension as available, partial, or unavailable, and returns `complete=False` when any requested dimension is unavailable or partial. Unsupported filters are not applied silently. Synthetic tests cover each supported selector, combined filters, missing values, validation, and 100-run determinism.

The metadata-only check against all 857 index rows found 618 `(event, stage)` keys with one tournament-stage candidate and 239 with multiple candidates; none had zero candidates. Ambiguous tournament IDs must remain absent rather than be selected by guess. Region and season are explicitly unavailable from the pinned schema; per-record missing tournament or agent IDs are reported as partial by the filter contract. The source rows and identifiers were not copied into the application repository. Source-to-segment construction and service/UI filter wiring remain unimplemented; no API route was added, and the existing FR-13 route allowlist remains in force.

## Audit chain

Audit entries include timestamp, actor, action, target, dataset/model references, outcome, `prev_hash`, and `hash`. The first entry links to 64 zeroes; each hash is SHA-256 of canonical JSON of the entry fields including the previous hash. SQLite triggers prevent updates and deletes. The pure verifier and persistence tests cover tampering, deletion, and ordering. The `audit verify` CLI command and full model/export/session audit coverage are not implemented yet.

## Export provenance not yet implemented

There are no model or export artifacts in Foundation. No claim is made for NFR-14's six-field export block (`dataset_id`, `dataset_sha256`, `model_sha256`, `parameters_sha256`, `code_version`, `generated_at` UTC), byte-identical artifact re-derivation, or card hashing. `scripts/check_provenance.py` remains an unimplemented later-phase checker; it was not run as a passing gate. Before implementing exports, timestamp reuse/canonicalization and the non-self-referential `card_sha256` definition still require approval.
