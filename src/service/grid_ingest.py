"""Incremental all-series GRID source ingestion (FR-1, FR-3, FR-28–31, FR-41)."""

import logging
import sqlite3
from collections import defaultdict
from dataclasses import dataclass

from src.adapter.database import transaction
from src.adapter.grid import GridSourceReader
from src.adapter.grid_registry import (
    GridGameSessionEntry,
    GridIngestionStatus,
    GridRegistryStore,
    GridSeriesRegistryEntry,
)
from src.adapter.metadata import MetadataRecord, load_metadata
from src.adapter.series_index import SeriesIndexEntry
from src.adapter.streaming import SourceFileState
from src.core.eligibility import assess_game, assess_series
from src.core.errors import ConfigError, DataIntegrityError, NotFoundError, ValidationError
from src.service.config import Settings
from src.service.context import ACTOR_CLI, Clock, database_session, utc_now
from src.service.logging_config import dataset_id_var, log_event

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class GridIngestResult:
    series_discovered: int
    series_ingested: int
    series_excluded: int
    series_failed: int
    series_unchanged: int
    event_records_streamed: int
    ability_records_streamed: int
    missing_ability_supplements: int


@dataclass(frozen=True)
class _SeriesResult:
    status: GridIngestionStatus
    unchanged: bool
    event_records: int
    ability_records: int
    missing_ability_supplement: bool


def _session_data(
    series_id: str, rows: list[MetadataRecord]
) -> tuple[tuple[GridGameSessionEntry, ...], bool | None, bool]:
    if not rows:
        return (), None, False

    assessments = tuple(assess_game(row) for row in rows)
    report = assess_series(rows)
    sessions = tuple(
        sorted(
            (
                GridGameSessionEntry(
                    title=assessment.title,
                    series_id=assessment.series_id,
                    game_id=assessment.game_id,
                    session=assessment.session,
                    session_valid=assessment.session_valid,
                    finished=assessment.finished,
                    eligible=assessment.eligible,
                    exclusion_reasons=tuple(
                        reason.value for reason in assessment.exclusion_reasons
                    ),
                )
                for assessment in assessments
            ),
            key=lambda row: (row.game_id, row.session),
        )
    )
    if any(row.series_id != series_id for row in sessions):
        raise DataIntegrityError(
            "games.csv: series_id does not match the discovered index row",
            field="series_id",
        )
    return sessions, report.complete, report.fully_excluded


def _same_state(
    store: GridRegistryStore,
    entry: GridSeriesRegistryEntry,
    sessions: tuple[GridGameSessionEntry, ...],
) -> bool:
    existing = store.get_series(entry.title, entry.series_id)
    return (
        existing is not None
        and existing.ingest_status in {GridIngestionStatus.INGESTED, GridIngestionStatus.EXCLUDED}
        and existing.feed_sha256 == entry.feed_sha256
        and existing.ability_sha256 == entry.ability_sha256
        and existing.ingest_status == entry.ingest_status
        and existing.series_complete == entry.series_complete
        and existing.exclusion_reasons == entry.exclusion_reasons
        and store.list_sessions(entry.title, entry.series_id) == sessions
    )


def _persist_series(
    connection: sqlite3.Connection,
    store: GridRegistryStore,
    entry: GridSeriesRegistryEntry,
    sessions: tuple[GridGameSessionEntry, ...],
    *,
    now: Clock,
) -> None:
    try:
        with transaction(connection):
            store.upsert_series(entry, actor=ACTOR_CLI)
            store.replace_sessions(
                entry.title,
                entry.series_id,
                sessions,
                actor=ACTOR_CLI,
                occurred_at=now(),
            )
    except sqlite3.Error as exc:
        raise DataIntegrityError(
            "GRID series registry update failed and was rolled back",
            field="grid_registry",
            remediation="Check database_path and rerun the source ingest.",
        ) from exc


def _process_series(
    connection: sqlite3.Connection,
    source: GridSourceReader,
    store: GridRegistryStore,
    entry: SeriesIndexEntry,
    game_rows: list[MetadataRecord],
    *,
    now: Clock,
) -> _SeriesResult:
    sessions, series_complete, all_sessions_excluded = _session_data(entry.series_id, game_rows)
    missing_ability = False
    event_records = 0
    ability_records = 0

    try:
        files = source.inspect_series(entry)
    except DataIntegrityError:
        registry_entry = GridSeriesRegistryEntry(
            title="val",
            series_id=entry.series_id,
            feed_sha256=None,
            ability_sha256=None,
            ingest_status=GridIngestionStatus.FAILED,
            series_complete=series_complete,
            exclusion_reasons=("UNSAFE_SOURCE_PATH",),
            updated_at=now(),
        )
        _persist_series(connection, store, registry_entry, sessions, now=now)
        return _SeriesResult(GridIngestionStatus.FAILED, False, 0, 0, False)

    if files.ability_supplement.state == SourceFileState.MISSING:
        missing_ability = True

    feed_path = files.event_feed.path
    feed_state = files.event_feed.state
    ability_path = files.ability_supplement.path
    ability_state = files.ability_supplement.state
    feed_sha256: str | None = None
    ability_sha256: str | None = None
    event_failure: str | None = None
    ability_failure: str | None = None
    if feed_state == SourceFileState.AVAILABLE:
        if feed_path is None:
            raise DataIntegrityError("file: available event feed has no path", field="file")
        try:
            feed_sha256 = source.sha256(feed_path, feed_kind="event")
        except NotFoundError:
            feed_state = SourceFileState.MISSING
        except (ConfigError, DataIntegrityError):
            event_failure = "UNREADABLE_EVENT_FEED"
    if ability_state == SourceFileState.AVAILABLE:
        if ability_path is None:
            raise DataIntegrityError(
                "ability_supplement: available supplement has no path",
                field="ability_supplement",
            )
        try:
            ability_sha256 = source.sha256(ability_path, feed_kind="ability")
        except NotFoundError:
            ability_state = SourceFileState.MISSING
            missing_ability = True
        except (ConfigError, DataIntegrityError):
            ability_failure = "UNREADABLE_ABILITY_SUPPLEMENT"

    reasons: tuple[str, ...]
    if feed_state == SourceFileState.MISSING:
        desired_status = GridIngestionStatus.EXCLUDED
        reasons = ("MISSING_EVENT_FEED",)
    elif not game_rows:
        desired_status = GridIngestionStatus.EXCLUDED
        reasons = ("NO_GAME_METADATA",)
    elif all_sessions_excluded:
        desired_status = GridIngestionStatus.EXCLUDED
        reasons = ("NO_ELIGIBLE_GAME_SESSIONS",)
    else:
        desired_status = GridIngestionStatus.INGESTED
        reasons = ()

    registry_entry = GridSeriesRegistryEntry(
        title="val",
        series_id=entry.series_id,
        feed_sha256=feed_sha256,
        ability_sha256=ability_sha256,
        ingest_status=desired_status,
        series_complete=series_complete,
        exclusion_reasons=reasons,
        updated_at=now(),
    )
    if (
        event_failure is None
        and ability_failure is None
        and _same_state(store, registry_entry, sessions)
    ):
        return _SeriesResult(desired_status, True, 0, 0, missing_ability)

    failure_reason = event_failure
    if failure_reason is None and feed_state == SourceFileState.AVAILABLE:
        if feed_path is None:
            failure_reason = "INVALID_EVENT_FEED"
        else:
            try:
                for _ in source.stream(feed_path, series_id=entry.series_id, feed_kind="event"):
                    event_records += 1
                if event_records == 0:
                    failure_reason = "EMPTY_EVENT_FEED"
            except (ConfigError, DataIntegrityError, NotFoundError):
                failure_reason = "INVALID_EVENT_FEED"

    if failure_reason is None and feed_state == SourceFileState.AVAILABLE:
        failure_reason = ability_failure
        if ability_state == SourceFileState.AVAILABLE:
            if ability_failure is not None:
                pass
            elif ability_path is None:
                failure_reason = "INVALID_ABILITY_SUPPLEMENT"
            else:
                try:
                    for _ in source.stream(
                        ability_path,
                        series_id=entry.series_id,
                        feed_kind="ability",
                    ):
                        ability_records += 1
                except (ConfigError, DataIntegrityError, NotFoundError):
                    failure_reason = "INVALID_ABILITY_SUPPLEMENT"

    if failure_reason is not None:
        registry_entry = GridSeriesRegistryEntry(
            title="val",
            series_id=entry.series_id,
            feed_sha256=feed_sha256,
            ability_sha256=ability_sha256,
            ingest_status=GridIngestionStatus.FAILED,
            series_complete=series_complete,
            exclusion_reasons=(failure_reason,),
            updated_at=now(),
        )

    _persist_series(connection, store, registry_entry, sessions, now=now)
    return _SeriesResult(
        registry_entry.ingest_status,
        False,
        event_records,
        ability_records,
        missing_ability,
    )


def ingest_grid_source(settings: Settings, *, now: Clock = utc_now) -> GridIngestResult:
    """Discover and incrementally process every indexed series in the configured source."""
    if settings.source != "grid":
        raise ValidationError("source: GRID ingest requires source='grid'")
    if settings.stl_data_dir is None:
        raise ConfigError("stl_data_dir: STL_DATA_DIR is required for GRID ingest")

    source = GridSourceReader(settings.stl_data_dir)
    series_entries = source.discover_series()
    catalog = load_metadata(settings.stl_data_dir)
    games_by_series: dict[str, list[MetadataRecord]] = defaultdict(list)
    for key, row in catalog.games.items():
        if key[0] == "val":
            games_by_series[key[1]].append(row)

    summary = {
        "series_ingested": 0,
        "series_excluded": 0,
        "series_failed": 0,
        "series_unchanged": 0,
        "event_records_streamed": 0,
        "ability_records_streamed": 0,
        "missing_ability_supplements": 0,
    }
    try:
        with database_session(settings, now=now) as connection:
            store = GridRegistryStore(connection)
            for entry in series_entries:
                token = dataset_id_var.set(entry.series_id)
                try:
                    series_result = _process_series(
                        connection,
                        source,
                        store,
                        entry,
                        games_by_series.get(entry.series_id, []),
                        now=now,
                    )
                finally:
                    dataset_id_var.reset(token)

                summary["series_" + series_result.status.value.lower()] += 1
                if series_result.unchanged:
                    summary["series_unchanged"] += 1
                summary["event_records_streamed"] += series_result.event_records
                summary["ability_records_streamed"] += series_result.ability_records
                summary["missing_ability_supplements"] += int(
                    series_result.missing_ability_supplement
                )
                log_event(
                    logger,
                    logging.INFO
                    if series_result.status != GridIngestionStatus.FAILED
                    else logging.ERROR,
                    "grid_series_ingest_completed",
                    dataset_id=entry.series_id,
                    status=series_result.status.value,
                    unchanged=series_result.unchanged,
                    event_records=series_result.event_records,
                    ability_records=series_result.ability_records,
                    missing_ability_supplement=series_result.missing_ability_supplement,
                )
    except sqlite3.Error as exc:
        raise DataIntegrityError(
            "GRID database session failed",
            field="database_path",
            remediation="Check database_path and rerun the source ingest.",
        ) from exc

    summary_result = GridIngestResult(series_discovered=len(series_entries), **summary)
    log_event(
        logger,
        logging.INFO if summary_result.series_failed == 0 else logging.ERROR,
        "grid_ingest_completed",
        source="grid",
        series_discovered=summary_result.series_discovered,
        series_ingested=summary_result.series_ingested,
        series_excluded=summary_result.series_excluded,
        series_failed=summary_result.series_failed,
        series_unchanged=summary_result.series_unchanged,
        event_records_streamed=summary_result.event_records_streamed,
        ability_records_streamed=summary_result.ability_records_streamed,
        missing_ability_supplements=summary_result.missing_ability_supplements,
    )
    return summary_result
