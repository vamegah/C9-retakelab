"""Local SQLite persistence for GRID series and eligibility state (FR-1, FR-30)."""

import sqlite3

import pytest

from src.adapter.audit import AuditLog
from src.adapter.database import transaction
from src.adapter.grid_registry import (
    GridGameSessionEntry,
    GridIngestionStatus,
    GridRegistryStore,
    GridSeriesRegistryEntry,
)
from src.core.errors import DataIntegrityError, NotFoundError, ValidationError
from tests.helpers import FIXED_NOW


def _series_entry(
    *,
    status: GridIngestionStatus = GridIngestionStatus.DISCOVERED,
    feed_sha256: str | None = None,
    reasons: tuple[str, ...] = (),
    series_complete: bool | None = None,
    updated_at: str = FIXED_NOW,
) -> GridSeriesRegistryEntry:
    return GridSeriesRegistryEntry(
        title="val",
        series_id="TEST-SERIES-1",
        feed_sha256=feed_sha256,
        ability_sha256=None,
        ingest_status=status,
        series_complete=series_complete,
        exclusion_reasons=reasons,
        updated_at=updated_at,
    )


def _session_entry(
    session: str,
    *,
    session_valid: bool = True,
    finished: bool = True,
) -> GridGameSessionEntry:
    reasons: list[str] = []
    if not session_valid:
        reasons.append("INVALID_SESSION")
    if not finished:
        reasons.append("INCOMPLETE_GAME")
    return GridGameSessionEntry(
        title="val",
        series_id="TEST-SERIES-1",
        game_id="TEST-GAME-1",
        session=session,
        session_valid=session_valid,
        finished=finished,
        eligible=session_valid and finished,
        exclusion_reasons=tuple(reasons),
    )


def _upsert_series(store: GridRegistryStore, entry: GridSeriesRegistryEntry) -> bool:
    return store.upsert_series(entry, actor="cli")


def _replace_sessions(
    store: GridRegistryStore,
    title: str,
    series_id: str,
    entries: tuple[GridGameSessionEntry, ...],
) -> bool:
    return store.replace_sessions(
        title,
        series_id,
        entries,
        actor="cli",
        occurred_at=FIXED_NOW,
    )


def test_series_registry_upsert_and_load_preserves_hashes_and_status(
    connection: sqlite3.Connection,
) -> None:
    entry = _series_entry(
        status=GridIngestionStatus.INGESTED,
        feed_sha256="a" * 64,
    )
    store = GridRegistryStore(connection)

    with transaction(connection):
        assert _upsert_series(store, entry)

    assert store.get_series("val", "TEST-SERIES-1") == entry
    entries = AuditLog(connection).entries()
    assert len(entries) == 1
    assert entries[0].action == "grid_series_status"


def test_identical_series_upsert_is_a_no_op_and_does_not_change_timestamp(
    connection: sqlite3.Connection,
) -> None:
    store = GridRegistryStore(connection)
    original = _series_entry()
    later = _series_entry(updated_at="2030-01-02T00:00:00Z")
    with transaction(connection):
        assert _upsert_series(store, original)
    with transaction(connection):
        assert not _upsert_series(store, later)

    assert store.get_series("val", "TEST-SERIES-1") == original
    assert len(AuditLog(connection).entries()) == 1


def test_changed_feed_hash_updates_series_state(connection: sqlite3.Connection) -> None:
    store = GridRegistryStore(connection)
    first = _series_entry(status=GridIngestionStatus.INGESTED, feed_sha256="a" * 64)
    changed = _series_entry(status=GridIngestionStatus.INGESTED, feed_sha256="b" * 64)
    with transaction(connection):
        _upsert_series(store, first)
    with transaction(connection):
        assert _upsert_series(store, changed)

    assert store.get_series("val", "TEST-SERIES-1") == changed


def test_excluded_series_and_source_completeness_are_persisted(
    connection: sqlite3.Connection,
) -> None:
    store = GridRegistryStore(connection)
    entry = _series_entry(
        status=GridIngestionStatus.EXCLUDED,
        reasons=("MISSING_EVENT_FEED",),
        series_complete=False,
    )

    with transaction(connection):
        assert _upsert_series(store, entry)

    assert store.get_series("val", "TEST-SERIES-1") == entry


@pytest.mark.parametrize("status", [GridIngestionStatus.EXCLUDED, GridIngestionStatus.FAILED])
def test_excluded_or_failed_series_requires_a_reason(
    connection: sqlite3.Connection, status: GridIngestionStatus
) -> None:
    with transaction(connection), pytest.raises(DataIntegrityError, match="require a reason"):
        _upsert_series(GridRegistryStore(connection), _series_entry(status=status))


def test_series_hash_must_be_a_lowercase_sha256_digest(connection: sqlite3.Connection) -> None:
    with pytest.raises(DataIntegrityError, match="lowercase SHA-256"):
        _upsert_series(
            GridRegistryStore(connection),
            _series_entry(status=GridIngestionStatus.INGESTED, feed_sha256="not-a-digest"),
        )


def test_session_rows_preserve_multiple_sessions_and_exclusion_reasons(
    connection: sqlite3.Connection,
) -> None:
    store = GridRegistryStore(connection)
    sessions = (
        _session_entry("1"),
        _session_entry("2", session_valid=False, finished=False),
    )
    with transaction(connection):
        _upsert_series(store, _series_entry())
        assert _replace_sessions(store, "val", "TEST-SERIES-1", sessions)

    assert store.list_sessions("val", "TEST-SERIES-1") == sessions
    assert store.list_sessions("val", "TEST-SERIES-1")[1].exclusion_reasons == (
        "INVALID_SESSION",
        "INCOMPLETE_GAME",
    )
    actions = [entry.action for entry in AuditLog(connection).entries()]
    assert actions == ["grid_series_status", "grid_game_sessions_replace"]


def test_identical_session_snapshot_is_a_no_op(connection: sqlite3.Connection) -> None:
    store = GridRegistryStore(connection)
    sessions = (_session_entry("1"), _session_entry("2", session_valid=False))
    with transaction(connection):
        _upsert_series(store, _series_entry())
        assert _replace_sessions(store, "val", "TEST-SERIES-1", sessions)
    with transaction(connection):
        assert not _replace_sessions(store, "val", "TEST-SERIES-1", tuple(reversed(sessions)))

    assert store.list_sessions("val", "TEST-SERIES-1") == sessions


def test_duplicate_game_session_keys_are_rejected_without_deleting_existing_rows(
    connection: sqlite3.Connection,
) -> None:
    store = GridRegistryStore(connection)
    first = _session_entry("1")
    with transaction(connection):
        _upsert_series(store, _series_entry())
        _replace_sessions(store, "val", "TEST-SERIES-1", (first,))

    with transaction(connection), pytest.raises(DataIntegrityError, match="duplicate game/session"):
        _replace_sessions(store, "val", "TEST-SERIES-1", (first, first))

    assert store.list_sessions("val", "TEST-SERIES-1") == (first,)


def test_session_eligibility_and_reason_flags_must_agree(
    connection: sqlite3.Connection,
) -> None:
    store = GridRegistryStore(connection)
    invalid = GridGameSessionEntry(
        title="val",
        series_id="TEST-SERIES-1",
        game_id="TEST-GAME-1",
        session="1",
        session_valid=False,
        finished=True,
        eligible=True,
        exclusion_reasons=(),
    )

    with transaction(connection):
        _upsert_series(store, _series_entry())
    with (
        transaction(connection),
        pytest.raises(DataIntegrityError, match="must match session_valid and finished"),
    ):
        _replace_sessions(store, "val", "TEST-SERIES-1", (invalid,))


def test_session_snapshot_requires_a_registered_series(connection: sqlite3.Connection) -> None:
    with transaction(connection), pytest.raises(NotFoundError, match="is not registered"):
        _replace_sessions(
            GridRegistryStore(connection), "val", "TEST-SERIES-1", (_session_entry("1"),)
        )


def test_registry_and_audit_changes_roll_back_together(connection: sqlite3.Connection) -> None:
    store = GridRegistryStore(connection)
    with pytest.raises(RuntimeError, match="abort"):
        with transaction(connection):
            _upsert_series(store, _series_entry())
            _replace_sessions(store, "val", "TEST-SERIES-1", (_session_entry("1"),))
            raise RuntimeError("abort")

    assert store.get_series("val", "TEST-SERIES-1") is None
    assert store.list_sessions("val", "TEST-SERIES-1") == ()
    assert AuditLog(connection).entries() == []


def test_database_constraints_reject_non_valorant_and_broken_foreign_keys(
    connection: sqlite3.Connection,
) -> None:
    with pytest.raises(ValidationError, match="only accepts VALORANT"):
        _upsert_series(
            GridRegistryStore(connection),
            GridSeriesRegistryEntry(
                title="lol",
                series_id="TEST-SERIES-1",
                feed_sha256=None,
                ability_sha256=None,
                ingest_status=GridIngestionStatus.DISCOVERED,
                series_complete=None,
                exclusion_reasons=(),
                updated_at=FIXED_NOW,
            ),
        )

    with pytest.raises(sqlite3.IntegrityError, match="CHECK constraint"):
        connection.execute(
            "INSERT INTO grid_series_registry "
            "(title, series_id, ingest_status, exclusion_reasons_json, updated_at) "
            "VALUES ('lol', 'x', 'DISCOVERED', '[]', ?)",
            (FIXED_NOW,),
        )

    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        connection.execute(
            "INSERT INTO grid_game_sessions "
            "(title, series_id, game_id, session, session_valid, finished, eligible, "
            "exclusion_reasons_json) VALUES ('val', 'missing', 'game', '1', 1, 1, 1, '[]')"
        )
