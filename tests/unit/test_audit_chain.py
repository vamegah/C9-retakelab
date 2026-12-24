import dataclasses
from typing import Any

import pytest

from src.core.audit import GENESIS_HASH, AuditEntry, chain_entry, compute_entry_hash, verify_chain
from src.core.errors import DataIntegrityError

FIELDS: dict[str, Any] = {
    "ts": "2026-12-23T10:00:00Z",
    "actor": "cli",
    "action": "dataset_ingest",
    "target": "dataset:unit-synthetic",
    "dataset_id": "unit-synthetic",
    "model_sha256": None,
    "outcome": "ingested",
}


def _chain(length: int) -> list[AuditEntry]:
    entries: list[AuditEntry] = []
    prev_hash = GENESIS_HASH
    for index in range(length):
        entry = chain_entry(prev_hash, **{**FIELDS, "ts": f"2026-12-23T10:00:0{index}Z"})
        entries.append(entry)
        prev_hash = entry.hash
    return entries


def test_genesis_hash_is_sixty_four_zeros() -> None:
    assert GENESIS_HASH == "0" * 64


def test_first_entry_links_to_genesis_and_next_entry_links_to_it() -> None:
    first, second = _chain(2)

    assert first.prev_hash == GENESIS_HASH
    assert second.prev_hash == first.hash
    assert len(first.hash) == 64 and first.hash != second.hash


def test_entry_hash_covers_every_field_and_the_previous_hash() -> None:
    baseline = compute_entry_hash(prev_hash=GENESIS_HASH, **FIELDS)
    changes: dict[str, Any] = {
        "ts": "2026-12-23T10:00:01Z",
        "actor": "service",
        "action": "dataset_load",
        "target": "dataset:other",
        "dataset_id": None,
        "model_sha256": "f" * 64,
        "outcome": "rejected:C9-DATA-001",
    }

    for name, value in changes.items():
        assert compute_entry_hash(prev_hash=GENESIS_HASH, **{**FIELDS, name: value}) != baseline
    assert compute_entry_hash(prev_hash="1" * 64, **FIELDS) != baseline


def test_valid_chain_and_empty_chain_verify() -> None:
    verify_chain([])
    verify_chain(_chain(5))


def test_edited_entry_is_detected_at_its_index() -> None:
    entries = _chain(4)
    entries[2] = dataclasses.replace(entries[2], outcome="noop")

    with pytest.raises(DataIntegrityError) as caught:
        verify_chain(entries)

    assert (caught.value.row_index, caught.value.field) == (2, "hash")


def test_rehashed_edit_breaks_the_link_of_the_following_entry() -> None:
    entries = _chain(4)
    forged = chain_entry(entries[0].hash, **{**FIELDS, "outcome": "forged"})
    entries[1] = forged

    with pytest.raises(DataIntegrityError) as caught:
        verify_chain(entries)

    assert (caught.value.row_index, caught.value.field) == (2, "prev_hash")


def test_deleted_and_reordered_entries_are_detected() -> None:
    entries = _chain(4)

    with pytest.raises(DataIntegrityError) as caught:
        verify_chain([entries[0], entries[2], entries[3]])
    assert (caught.value.row_index, caught.value.field) == (1, "prev_hash")

    with pytest.raises(DataIntegrityError) as caught:
        verify_chain([entries[1], entries[0]])
    assert (caught.value.row_index, caught.value.field) == (0, "prev_hash")
