"""SQLite persistence for GRID series and session status (FR-1, FR-30, FR-41)."""

import json
import re
import sqlite3
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from src.adapter.audit import AuditLog
from src.core.errors import ConfigError, DataIntegrityError, NotFoundError, ValidationError

_SHA256: Final = re.compile(r"^[0-9a-f]{64}$")
_SELECT_SERIES: Final = (
    "SELECT title, series_id, feed_sha256, ability_sha256, ingest_status, series_complete, "
    "exclusion_reasons_json, updated_at FROM grid_series_registry "
    "WHERE title = ? AND series_id = ?"
)
_UPSERT_SERIES: Final = (
    "INSERT INTO grid_series_registry "
    "(title, series_id, feed_sha256, ability_sha256, ingest_status, series_complete, "
    "exclusion_reasons_json, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
    "ON CONFLICT (title, series_id) DO UPDATE SET "
    "feed_sha256 = excluded.feed_sha256, ability_sha256 = excluded.ability_sha256, "
    "ingest_status = excluded.ingest_status, series_complete = excluded.series_complete, "
    "exclusion_reasons_json = excluded.exclusion_reasons_json, updated_at = excluded.updated_at "
    "WHERE grid_series_registry.feed_sha256 IS NOT excluded.feed_sha256 "
    "OR grid_series_registry.ability_sha256 IS NOT excluded.ability_sha256 "
    "OR grid_series_registry.ingest_status IS NOT excluded.ingest_status "
    "OR grid_series_registry.series_complete IS NOT excluded.series_complete "
    "OR grid_series_registry.exclusion_reasons_json IS NOT excluded.exclusion_reasons_json"
)
_SELECT_SESSIONS: Final = (
    "SELECT title, series_id, game_id, session, session_valid, finished, eligible, "
    "exclusion_reasons_json FROM grid_game_sessions "
    "WHERE title = ? AND series_id = ? ORDER BY game_id, session"
)
_DELETE_SESSIONS: Final = "DELETE FROM grid_game_sessions WHERE title = ? AND series_id = ?"
_INSERT_SESSION: Final = (
    "INSERT INTO grid_game_sessions "
    "(title, series_id, game_id, session, session_valid, finished, eligible, "
    "exclusion_reasons_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
)


class GridIngestionStatus(StrEnum):
    DISCOVERED = "DISCOVERED"
    INGESTED = "INGESTED"
    EXCLUDED = "EXCLUDED"
    FAILED = "FAILED"


@dataclass(frozen=True)
class GridSeriesRegistryEntry:
    title: str
    series_id: str
    feed_sha256: str | None
    ability_sha256: str | None
    ingest_status: GridIngestionStatus
    series_complete: bool | None
    exclusion_reasons: tuple[str, ...]
    updated_at: str


@dataclass(frozen=True)
class GridGameSessionEntry:
    title: str
    series_id: str
    game_id: str
    session: str
    session_valid: bool
    finished: bool
    eligible: bool
    exclusion_reasons: tuple[str, ...]


def _validate_title_id(title: str, series_id: str) -> None:
    if title != "val":
        raise ValidationError("title: GRID series registry only accepts VALORANT rows")
    if not series_id or series_id.strip() != series_id:
        raise DataIntegrityError("series_id: must be non-empty without padding", field="series_id")


def _validate_hash(value: str | None, field: str) -> None:
    if value is not None and _SHA256.fullmatch(value) is None:
        raise DataIntegrityError(f"{field}: expected a lowercase SHA-256 digest", field=field)


def _validate_reasons(reasons: tuple[str, ...], field: str) -> None:
    if any(not reason or reason.strip() != reason for reason in reasons):
        raise DataIntegrityError(f"{field}: reason codes must be non-empty strings", field=field)
    if len(reasons) != len(set(reasons)):
        raise DataIntegrityError(f"{field}: duplicate reason codes are not allowed", field=field)


def _encode_reasons(reasons: tuple[str, ...], field: str) -> str:
    _validate_reasons(reasons, field)
    return json.dumps(list(reasons), ensure_ascii=False, separators=(",", ":"))


def _decode_reasons(value: object, field: str) -> tuple[str, ...]:
    try:
        decoded = json.loads(str(value))
    except (TypeError, json.JSONDecodeError) as exc:
        raise DataIntegrityError(
            f"{field}: stored reason list is not valid JSON", field=field
        ) from exc
    if not isinstance(decoded, list) or not all(isinstance(reason, str) for reason in decoded):
        raise DataIntegrityError(
            f"{field}: stored reason list must be a JSON string array", field=field
        )
    reasons = tuple(decoded)
    _validate_reasons(reasons, field)
    return reasons


def _validate_series_entry(entry: GridSeriesRegistryEntry) -> tuple[object, ...]:
    _validate_title_id(entry.title, entry.series_id)
    _validate_hash(entry.feed_sha256, "feed_sha256")
    _validate_hash(entry.ability_sha256, "ability_sha256")
    reasons_json = _encode_reasons(entry.exclusion_reasons, "exclusion_reasons")
    if entry.ingest_status in {GridIngestionStatus.EXCLUDED, GridIngestionStatus.FAILED}:
        if not entry.exclusion_reasons:
            raise DataIntegrityError(
                "exclusion_reasons: EXCLUDED and FAILED series require a reason",
                field="exclusion_reasons",
            )
    elif entry.exclusion_reasons:
        raise DataIntegrityError(
            "exclusion_reasons: only EXCLUDED and FAILED series may have series-level reasons",
            field="exclusion_reasons",
        )
    if entry.ingest_status == GridIngestionStatus.INGESTED and entry.feed_sha256 is None:
        raise DataIntegrityError(
            "feed_sha256: INGESTED series require a feed digest", field="feed_sha256"
        )
    if not entry.updated_at or entry.updated_at.strip() != entry.updated_at:
        raise DataIntegrityError("updated_at: value is required", field="updated_at")
    if entry.series_complete is not None and not isinstance(entry.series_complete, bool):
        raise DataIntegrityError(
            "series_complete: expected a boolean or None", field="series_complete"
        )
    return (
        entry.title,
        entry.series_id,
        entry.feed_sha256,
        entry.ability_sha256,
        entry.ingest_status.value,
        None if entry.series_complete is None else int(entry.series_complete),
        reasons_json,
        entry.updated_at,
    )


def _validate_session(
    entry: GridGameSessionEntry, title: str, series_id: str
) -> tuple[object, ...]:
    _validate_title_id(entry.title, entry.series_id)
    if (entry.title, entry.series_id) != (title, series_id):
        raise ValidationError("series_id: session rows must belong to the requested series")
    for field, value in (("game_id", entry.game_id), ("session", entry.session)):
        if not value or value.strip() != value:
            raise DataIntegrityError(
                f"{field}: value must be non-empty without padding", field=field
            )
    if any(
        type(value) is not bool for value in (entry.session_valid, entry.finished, entry.eligible)
    ):
        raise DataIntegrityError("session flags must be booleans", field="session_valid")

    expected_reasons: list[str] = []
    if not entry.session_valid:
        expected_reasons.append("INVALID_SESSION")
    if not entry.finished:
        expected_reasons.append("INCOMPLETE_GAME")
    if entry.eligible != (entry.session_valid and entry.finished):
        raise DataIntegrityError(
            "eligible: must match session_valid and finished", field="eligible"
        )
    if entry.exclusion_reasons != tuple(expected_reasons):
        raise DataIntegrityError(
            "exclusion_reasons: must reflect the session validity and completion flags",
            field="exclusion_reasons",
        )

    return (
        entry.title,
        entry.series_id,
        entry.game_id,
        entry.session,
        int(entry.session_valid),
        int(entry.finished),
        int(entry.eligible),
        _encode_reasons(entry.exclusion_reasons, "exclusion_reasons"),
    )


class GridRegistryStore:
    """Store local series/session status; the caller owns the transaction and audit row."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def _require_transaction(self) -> None:
        if not self._connection.in_transaction:
            raise ConfigError(
                "GRID registry writes must share a transaction with their audit entries"
            )

    def get_series(self, title: str, series_id: str) -> GridSeriesRegistryEntry | None:
        _validate_title_id(title, series_id)
        row = self._connection.execute(_SELECT_SERIES, (title, series_id)).fetchone()
        if row is None:
            return None
        try:
            status = GridIngestionStatus(str(row[4]))
        except ValueError as exc:
            raise DataIntegrityError(
                "ingest_status: unknown stored status", field="ingest_status"
            ) from exc
        complete = row[5]
        if complete not in (None, 0, 1):
            raise DataIntegrityError(
                "series_complete: invalid stored flag", field="series_complete"
            )
        entry = GridSeriesRegistryEntry(
            title=str(row[0]),
            series_id=str(row[1]),
            feed_sha256=None if row[2] is None else str(row[2]),
            ability_sha256=None if row[3] is None else str(row[3]),
            ingest_status=status,
            series_complete=None if complete is None else bool(complete),
            exclusion_reasons=_decode_reasons(row[6], "exclusion_reasons"),
            updated_at=str(row[7]),
        )
        _validate_series_entry(entry)
        return entry

    def upsert_series(self, entry: GridSeriesRegistryEntry, *, actor: str) -> bool:
        """Insert/update state and audit changes in the caller's transaction."""
        parameters = _validate_series_entry(entry)
        if not actor or actor.strip() != actor:
            raise ValidationError("actor: value must be non-empty without padding")
        self._require_transaction()
        before = self._connection.total_changes
        self._connection.execute(_UPSERT_SERIES, parameters)
        changed = self._connection.total_changes > before
        if changed:
            AuditLog(self._connection).append(
                ts=entry.updated_at,
                actor=actor,
                action="grid_series_status",
                target=f"series:{entry.title}:{entry.series_id}",
                dataset_id=entry.series_id,
                model_sha256=None,
                outcome=entry.ingest_status.value,
            )
        return changed

    def list_sessions(self, title: str, series_id: str) -> tuple[GridGameSessionEntry, ...]:
        _validate_title_id(title, series_id)
        rows = self._connection.execute(_SELECT_SESSIONS, (title, series_id)).fetchall()
        entries = tuple(
            GridGameSessionEntry(
                title=str(row[0]),
                series_id=str(row[1]),
                game_id=str(row[2]),
                session=str(row[3]),
                session_valid=bool(row[4]),
                finished=bool(row[5]),
                eligible=bool(row[6]),
                exclusion_reasons=_decode_reasons(row[7], "exclusion_reasons"),
            )
            for row in rows
        )
        for entry in entries:
            _validate_session(entry, title, series_id)
        return entries

    def replace_sessions(
        self,
        title: str,
        series_id: str,
        entries: tuple[GridGameSessionEntry, ...],
        *,
        actor: str,
        occurred_at: str,
    ) -> bool:
        """Replace sessions and audit changed snapshots within the caller's transaction."""
        _validate_title_id(title, series_id)
        parameters = tuple(_validate_session(entry, title, series_id) for entry in entries)
        if not actor or actor.strip() != actor:
            raise ValidationError("actor: value must be non-empty without padding")
        if not occurred_at or occurred_at.strip() != occurred_at:
            raise ValidationError("occurred_at: value must be non-empty without padding")
        keys = {(entry.game_id, entry.session) for entry in entries}
        if len(keys) != len(entries):
            raise DataIntegrityError("game_id: duplicate game/session rows", field="game_id")
        self._require_transaction()
        if self.get_series(title, series_id) is None:
            raise NotFoundError(
                f"GRID series {series_id!r} is not registered",
                remediation="Register the series before recording game sessions.",
            )
        ordered = tuple(sorted(entries, key=lambda entry: (entry.game_id, entry.session)))
        if self.list_sessions(title, series_id) == ordered:
            return False
        self._connection.execute(_DELETE_SESSIONS, (title, series_id))
        self._connection.executemany(_INSERT_SESSION, parameters)
        AuditLog(self._connection).append(
            ts=occurred_at,
            actor=actor,
            action="grid_game_sessions_replace",
            target=f"series:{title}:{series_id}",
            dataset_id=series_id,
            model_sha256=None,
            outcome=f"sessions_recorded:{len(entries)}",
        )
        return True
