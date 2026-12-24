"""Append-only, hash-chained audit persistence (NFR-19, FR-21)."""

import sqlite3
from typing import Any

import pytest

from src.adapter.audit import AuditLog
from src.adapter.database import transaction
from src.core.audit import GENESIS_HASH, verify_chain
from src.core.errors import DataIntegrityError
from tests.helpers import FIXED_NOW

ENTRY: dict[str, Any] = {
    "ts": FIXED_NOW,
    "actor": "cli",
    "action": "dataset_ingest",
    "target": "dataset:unit-synthetic",
    "dataset_id": "unit-synthetic",
    "model_sha256": None,
    "outcome": "ingested",
}


def _append(connection: sqlite3.Connection, **overrides: Any) -> None:
    with transaction(connection):
        AuditLog(connection).append(**{**ENTRY, **overrides})


def test_new_database_has_an_empty_and_valid_audit_chain(connection: sqlite3.Connection) -> None:
    entries = AuditLog(connection).entries()

    assert entries == []
    verify_chain(entries)


def test_entries_carry_every_nfr19_field_and_chain_from_genesis(
    connection: sqlite3.Connection,
) -> None:
    _append(connection)
    _append(connection, actor="service", action="dataset_load", outcome="verified")
    _append(connection, actor="service", action="dataset_load", outcome="rejected:C9-DATA-001")

    entries = AuditLog(connection).entries()

    assert [entry.outcome for entry in entries] == [
        "ingested",
        "verified",
        "rejected:C9-DATA-001",
    ]
    first = entries[0]
    assert (first.ts, first.actor, first.action, first.target) == (
        FIXED_NOW,
        "cli",
        "dataset_ingest",
        "dataset:unit-synthetic",
    )
    assert (first.dataset_id, first.model_sha256) == ("unit-synthetic", None)
    assert first.prev_hash == GENESIS_HASH
    assert [entry.prev_hash for entry in entries[1:]] == [entry.hash for entry in entries[:-1]]
    verify_chain(entries)


def test_append_returns_the_persisted_entry(connection: sqlite3.Connection) -> None:
    with transaction(connection):
        returned = AuditLog(connection).append(**ENTRY)

    assert AuditLog(connection).entries() == [returned]


def test_entry_appended_in_a_rolled_back_transaction_is_not_kept(
    connection: sqlite3.Connection,
) -> None:
    _append(connection)

    with pytest.raises(RuntimeError), transaction(connection):
        AuditLog(connection).append(**{**ENTRY, "outcome": "never-committed"})
        raise RuntimeError("abort")

    entries = AuditLog(connection).entries()
    assert [entry.outcome for entry in entries] == ["ingested"]
    verify_chain(entries)


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE audit_log SET outcome = 'rewritten' WHERE seq = 1",
        "UPDATE audit_log SET hash = prev_hash WHERE seq = 2",
        "DELETE FROM audit_log WHERE seq = 1",
        "DELETE FROM audit_log",
    ],
)
def test_stored_entries_cannot_be_updated_or_deleted(
    connection: sqlite3.Connection, statement: str
) -> None:
    _append(connection)
    _append(connection, outcome="noop")
    before = AuditLog(connection).entries()

    with pytest.raises(sqlite3.IntegrityError, match="audit_log is append-only"):
        connection.execute(statement)

    assert AuditLog(connection).entries() == before


def test_chain_verification_detects_an_edit_made_behind_the_triggers(
    connection: sqlite3.Connection,
) -> None:
    for outcome in ("ingested", "verified", "verified"):
        _append(connection, outcome=outcome)
    connection.execute("DROP TRIGGER audit_log_no_update")
    connection.execute("UPDATE audit_log SET outcome = 'rewritten' WHERE seq = 2")

    with pytest.raises(DataIntegrityError) as caught:
        verify_chain(AuditLog(connection).entries())

    assert (caught.value.row_index, caught.value.field) == (1, "hash")


def test_chain_verification_detects_a_removed_entry(connection: sqlite3.Connection) -> None:
    for outcome in ("ingested", "verified", "verified"):
        _append(connection, outcome=outcome)
    connection.execute("DROP TRIGGER audit_log_no_delete")
    connection.execute("DELETE FROM audit_log WHERE seq = 2")

    with pytest.raises(DataIntegrityError) as caught:
        verify_chain(AuditLog(connection).entries())

    assert (caught.value.row_index, caught.value.field) == (1, "prev_hash")
