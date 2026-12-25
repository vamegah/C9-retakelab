"""All-series GRID ingest tests using synthetic external-source files."""

import csv
import json
from contextlib import closing
from pathlib import Path

import pytest
import zstandard

from src.adapter.audit import AuditLog
from src.adapter.database import connect
from src.adapter.grid_registry import GridIngestionStatus, GridRegistryStore
from src.cli import EXIT_OK, main
from src.service.config import Settings
from src.service.grid_ingest import ingest_grid_source
from tests.helpers import FIXED_NOW, REPO_ROOT

SERIES_HEADERS = (
    "series_id",
    "event",
    "stage",
    "scheduled_start",
    "teams",
    "file",
    "ability_supplement",
)
METADATA_HEADERS = {
    "tournaments.csv": (
        "title",
        "tournament_id",
        "tournament_name",
        "event",
        "event_tournament_id",
        "stage",
        "series_count",
        "first_scheduled",
        "last_scheduled",
    ),
    "teams.csv": (
        "title",
        "team_id",
        "name",
        "other_names",
        "series_count",
        "events",
        "first_seen",
        "last_seen",
    ),
    "players.csv": (
        "title",
        "player_id",
        "name",
        "other_names",
        "latest_team_id",
        "latest_team_name",
        "team_ids",
        "series_count",
        "first_seen",
        "last_seen",
    ),
    "characters.csv": ("title", "character_id", "name", "games_played"),
    "games.csv": (
        "title",
        "series_id",
        "game_id",
        "game_number",
        "map",
        "patch",
        "started_at",
        "finished",
        "winner_team_id",
        "team1_id",
        "team1_name",
        "team1_side",
        "team1_score",
        "team2_id",
        "team2_name",
        "team2_side",
        "team2_score",
        "session",
        "session_valid",
    ),
    "rosters.csv": (
        "title",
        "series_id",
        "game_id",
        "game_number",
        "team_id",
        "team_name",
        "side",
        "player_id",
        "player_name",
        "character_id",
        "character_name",
        "participation_status",
        "session",
    ),
}


def _write_csv(path: Path, headers: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)


def _write_zstd_jsonl(path: Path, records: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = b"".join((json.dumps(record) + "\n").encode("utf-8") for record in records)
    path.write_bytes(zstandard.ZstdCompressor().compress(content))


def _write_source(root: Path) -> tuple[Path, Path]:
    series_ids = ("SYNTHETIC-AMERICAS-01", "SYNTHETIC-PACIFIC-01")
    _write_csv(
        root / "val" / "series.csv",
        SERIES_HEADERS,
        [
            {
                "series_id": series_ids[0],
                "event": "SYNTHETIC Americas Event",
                "stage": "SYNTHETIC Group Stage",
                "scheduled_start": "2030-01-01T00:00:00Z",
                "teams": "SYNTHETIC A vs B",
                "file": "val/events_synthetic_americas.zst",
                "ability_supplement": "val-ability-supplements/abilities_synthetic_americas.zst",
            },
            {
                "series_id": series_ids[1],
                "event": "SYNTHETIC Pacific Event",
                "stage": "SYNTHETIC Group Stage",
                "scheduled_start": "2030-01-02T00:00:00Z",
                "teams": "SYNTHETIC C vs D",
                "file": "val/events_synthetic_pacific.zst",
                "ability_supplement": "val-ability-supplements/abilities_synthetic_pacific.zst",
            },
        ],
    )
    _write_zstd_jsonl(
        root / "val" / "events_synthetic_americas.zst",
        [
            {"grid_event_id": "SYNTHETIC-EVENT-01", "event_type": "SYNTHETIC"},
            {"grid_event_id": "SYNTHETIC-EVENT-02", "event_type": "SYNTHETIC"},
        ],
    )
    _write_zstd_jsonl(
        root / "val-ability-supplements" / "abilities_synthetic_americas.zst",
        [{"grid_event_id": "SYNTHETIC-EVENT-01", "ability": "SYNTHETIC"}],
    )

    _write_csv(
        root / "meta" / "tournaments.csv",
        METADATA_HEADERS["tournaments.csv"],
        [
            {
                "title": "val",
                "tournament_id": "SYNTHETIC-TOURNAMENT-01",
                "tournament_name": "SYNTHETIC Tournament",
                "event": "SYNTHETIC Americas Event",
                "event_tournament_id": "",
                "stage": "SYNTHETIC Group Stage",
                "series_count": "1",
                "first_scheduled": "2030-01-01T00:00:00Z",
                "last_scheduled": "2030-01-01T00:00:00Z",
            }
        ],
    )
    _write_csv(
        root / "meta" / "teams.csv",
        METADATA_HEADERS["teams.csv"],
        [
            {
                "title": "val",
                "team_id": "SYNTHETIC-TEAM-01",
                "name": "SYNTHETIC Team A",
                "other_names": "",
                "series_count": "1",
                "events": "SYNTHETIC Americas Event",
                "first_seen": "2030-01-01",
                "last_seen": "2030-01-01",
            }
        ],
    )
    _write_csv(
        root / "meta" / "players.csv",
        METADATA_HEADERS["players.csv"],
        [
            {
                "title": "val",
                "player_id": "SYNTHETIC-PLAYER-01",
                "name": "SYNTHETIC Player",
                "other_names": "",
                "latest_team_id": "SYNTHETIC-TEAM-01",
                "latest_team_name": "SYNTHETIC Team A",
                "team_ids": "SYNTHETIC-TEAM-01",
                "series_count": "1",
                "first_seen": "2030-01-01",
                "last_seen": "2030-01-01",
            }
        ],
    )
    _write_csv(
        root / "meta" / "characters.csv",
        METADATA_HEADERS["characters.csv"],
        [
            {
                "title": "val",
                "character_id": "SYNTHETIC-AGENT-01",
                "name": "SYNTHETIC Agent",
                "games_played": "1",
            }
        ],
    )
    _write_csv(
        root / "meta" / "games.csv",
        METADATA_HEADERS["games.csv"],
        [
            _game_row(series_ids[0], "SYNTHETIC-GAME-01", "1", "true", "true"),
            _game_row(series_ids[1], "SYNTHETIC-GAME-02", "2", "false", "false"),
        ],
    )
    _write_csv(
        root / "meta" / "rosters.csv",
        METADATA_HEADERS["rosters.csv"],
        [
            _roster_row(series_ids[0], "SYNTHETIC-GAME-01", "1"),
            _roster_row(series_ids[1], "SYNTHETIC-GAME-02", "2"),
        ],
    )
    return root, root / "var" / "retakelab.db"


def _game_row(
    series_id: str,
    game_id: str,
    session: str,
    session_valid: str,
    finished: str,
) -> dict[str, str]:
    return {
        "title": "val",
        "series_id": series_id,
        "game_id": game_id,
        "game_number": "1",
        "map": "SYNTHETIC Map",
        "patch": "SYNTHETIC Patch",
        "started_at": "2030-01-01T00:00:00Z",
        "finished": finished,
        "winner_team_id": "SYNTHETIC-TEAM-01",
        "team1_id": "SYNTHETIC-TEAM-01",
        "team1_name": "SYNTHETIC Team A",
        "team1_side": "attack",
        "team1_score": "0",
        "team2_id": "SYNTHETIC-TEAM-02",
        "team2_name": "SYNTHETIC Team B",
        "team2_side": "defense",
        "team2_score": "0",
        "session": session,
        "session_valid": session_valid,
    }


def _roster_row(series_id: str, game_id: str, session: str) -> dict[str, str]:
    return {
        "title": "val",
        "series_id": series_id,
        "game_id": game_id,
        "game_number": "1",
        "team_id": "SYNTHETIC-TEAM-01",
        "team_name": "SYNTHETIC Team A",
        "side": "attack",
        "player_id": "SYNTHETIC-PLAYER-01",
        "player_name": "SYNTHETIC Player",
        "character_id": "SYNTHETIC-AGENT-01",
        "character_name": "SYNTHETIC Agent",
        "participation_status": "active",
        "session": session,
    }


def _settings(root: Path, database_path: Path) -> Settings:
    return Settings(
        source="grid",
        stl_data_dir=root,
        database_path=database_path,
        migrations_dir=REPO_ROOT / "migrations",
    )


def test_all_series_ingest_is_incremental_and_records_exclusions(tmp_path: Path) -> None:
    root, database_path = _write_source(tmp_path / "external-source")
    settings = _settings(root, database_path)

    def now() -> str:
        return FIXED_NOW

    first = ingest_grid_source(settings, now=now)

    assert first.series_discovered == 2
    assert first.series_ingested == 1
    assert first.series_excluded == 1
    assert first.series_failed == 0
    assert first.event_records_streamed == 2
    assert first.ability_records_streamed == 1
    assert first.missing_ability_supplements == 1

    with closing(connect(database_path)) as connection:
        store = GridRegistryStore(connection)
        ingested = store.get_series("val", "SYNTHETIC-AMERICAS-01")
        excluded = store.get_series("val", "SYNTHETIC-PACIFIC-01")
        assert ingested is not None and ingested.ingest_status == GridIngestionStatus.INGESTED
        assert ingested.feed_sha256 is not None and len(ingested.feed_sha256) == 64
        assert excluded is not None and excluded.ingest_status == GridIngestionStatus.EXCLUDED
        assert excluded.exclusion_reasons == ("MISSING_EVENT_FEED",)
        assert store.list_sessions("val", "SYNTHETIC-AMERICAS-01")[0].eligible
        pacific_session = store.list_sessions("val", "SYNTHETIC-PACIFIC-01")[0]
        assert not pacific_session.eligible
        assert pacific_session.exclusion_reasons == (
            "INVALID_SESSION",
            "INCOMPLETE_GAME",
        )
        audit_count = len(AuditLog(connection).entries())
        assert audit_count == 4

    second = ingest_grid_source(settings, now=now)

    assert second.series_discovered == 2
    assert second.series_unchanged == 2
    assert second.event_records_streamed == 0
    with closing(connect(database_path)) as connection:
        assert len(AuditLog(connection).entries()) == audit_count

    _write_zstd_jsonl(
        root / "val" / "events_synthetic_americas.zst",
        [
            {"grid_event_id": "SYNTHETIC-EVENT-01", "event_type": "SYNTHETIC"},
            {"grid_event_id": "SYNTHETIC-EVENT-02", "event_type": "SYNTHETIC"},
            {"grid_event_id": "SYNTHETIC-EVENT-03", "event_type": "SYNTHETIC"},
        ],
    )
    changed = ingest_grid_source(settings, now=now)
    assert changed.series_unchanged == 1
    assert changed.event_records_streamed == 3
    with closing(connect(database_path)) as connection:
        assert len(AuditLog(connection).entries()) == audit_count + 1


def test_cli_dispatches_grid_ingest_without_reusing_fixture_dataset_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, database_path = _write_source(tmp_path / "external-source")
    settings = _settings(root, database_path)
    config = tmp_path / "grid.json"
    config.write_text(
        json.dumps(
            {
                "source": "grid",
                "stl_data_dir": str(root),
                "database_path": str(database_path),
                "migrations_dir": str(settings.migrations_dir),
                "log_file": str(tmp_path / "logs" / "retakelab.jsonl"),
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("C9_SOURCE", "grid")
    monkeypatch.setenv("STL_DATA_DIR", str(root))
    monkeypatch.setenv("C9_DATASET_ID", "retakelab-synthetic-v1")

    assert main(["ingest", "--config", str(config)]) == EXIT_OK
    with closing(connect(database_path)) as connection:
        assert GridRegistryStore(connection).get_series("val", "SYNTHETIC-AMERICAS-01")
