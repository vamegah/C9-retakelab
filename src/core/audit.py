"""Pure hash-chain arithmetic for the audit trail (NFR-19, FR-21).

Each entry's ``hash`` is the SHA-256 of the canonical JSON of its fields
together with the previous entry's hash. The first entry links to
``GENESIS_HASH``.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from src.core.errors import DataIntegrityError
from src.core.hashing import canonical_sha256

GENESIS_HASH: Final = "0" * 64


@dataclass(frozen=True)
class AuditEntry:
    ts: str
    actor: str
    action: str
    target: str
    dataset_id: str | None
    model_sha256: str | None
    outcome: str
    prev_hash: str
    hash: str


def compute_entry_hash(
    *,
    ts: str,
    actor: str,
    action: str,
    target: str,
    dataset_id: str | None,
    model_sha256: str | None,
    outcome: str,
    prev_hash: str,
) -> str:
    return canonical_sha256(
        {
            "ts": ts,
            "actor": actor,
            "action": action,
            "target": target,
            "dataset_id": dataset_id,
            "model_sha256": model_sha256,
            "outcome": outcome,
            "prev_hash": prev_hash,
        }
    )


def chain_entry(
    prev_hash: str,
    *,
    ts: str,
    actor: str,
    action: str,
    target: str,
    dataset_id: str | None,
    model_sha256: str | None,
    outcome: str,
) -> AuditEntry:
    return AuditEntry(
        ts=ts,
        actor=actor,
        action=action,
        target=target,
        dataset_id=dataset_id,
        model_sha256=model_sha256,
        outcome=outcome,
        prev_hash=prev_hash,
        hash=compute_entry_hash(
            ts=ts,
            actor=actor,
            action=action,
            target=target,
            dataset_id=dataset_id,
            model_sha256=model_sha256,
            outcome=outcome,
            prev_hash=prev_hash,
        ),
    )


def verify_chain(entries: Sequence[AuditEntry]) -> None:
    """Raise ``DataIntegrityError`` at the first entry that breaks the chain."""
    expected_prev = GENESIS_HASH
    for index, entry in enumerate(entries):
        if entry.prev_hash != expected_prev:
            raise DataIntegrityError(
                f"audit_log[{index}].prev_hash: does not link to the previous entry",
                row_index=index,
                field="prev_hash",
            )
        expected_hash = compute_entry_hash(
            ts=entry.ts,
            actor=entry.actor,
            action=entry.action,
            target=entry.target,
            dataset_id=entry.dataset_id,
            model_sha256=entry.model_sha256,
            outcome=entry.outcome,
            prev_hash=entry.prev_hash,
        )
        if entry.hash != expected_hash:
            raise DataIntegrityError(
                f"audit_log[{index}].hash: does not match the entry content",
                row_index=index,
                field="hash",
            )
        expected_prev = entry.hash
