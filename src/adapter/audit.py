"""Append-only, hash-chained ``audit_log`` persistence (NFR-19, FR-21)."""

import sqlite3
from typing import Final

from src.core.audit import GENESIS_HASH, AuditEntry, chain_entry

_SELECT_LAST_HASH: Final = "SELECT hash FROM audit_log ORDER BY seq DESC LIMIT 1"
_INSERT_ENTRY: Final = (
    "INSERT INTO audit_log "
    "(ts, actor, action, target, dataset_id, model_sha256, outcome, prev_hash, hash) "
    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
)
_SELECT_ENTRIES: Final = (
    "SELECT ts, actor, action, target, dataset_id, model_sha256, outcome, prev_hash, hash "
    "FROM audit_log ORDER BY seq"
)


class AuditLog:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def append(
        self,
        *,
        ts: str,
        actor: str,
        action: str,
        target: str,
        dataset_id: str | None,
        model_sha256: str | None,
        outcome: str,
    ) -> AuditEntry:
        """Chain a new entry to the last one. The caller owns the write transaction."""
        last = self._connection.execute(_SELECT_LAST_HASH).fetchone()
        entry = chain_entry(
            GENESIS_HASH if last is None else str(last[0]),
            ts=ts,
            actor=actor,
            action=action,
            target=target,
            dataset_id=dataset_id,
            model_sha256=model_sha256,
            outcome=outcome,
        )
        self._connection.execute(
            _INSERT_ENTRY,
            (
                entry.ts,
                entry.actor,
                entry.action,
                entry.target,
                entry.dataset_id,
                entry.model_sha256,
                entry.outcome,
                entry.prev_hash,
                entry.hash,
            ),
        )
        return entry

    def entries(self) -> list[AuditEntry]:
        return [AuditEntry(*row) for row in self._connection.execute(_SELECT_ENTRIES)]
