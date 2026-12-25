"""Metadata catalog tests using synthetic, non-source GRID identifiers."""

import csv
from pathlib import Path

import pytest

from src.adapter.metadata import load_metadata
from src.core.errors import DataIntegrityError, NotFoundError

HEADERS = {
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


def _rows() -> dict[str, list[dict[str, str]]]:
    return {
        "tournaments.csv": [
            {
                "title": "val",
                "tournament_id": "TEST-TOURNAMENT-1",
                "tournament_name": "SYNTHETIC Cup",
                "event": "SYNTHETIC Event",
                "event_tournament_id": "",
                "stage": "SYNTHETIC Stage",
                "series_count": "1",
                "first_scheduled": "2030-01-01T00:00:00Z",
                "last_scheduled": "2030-01-01T00:00:00Z",
            }
        ],
        "teams.csv": [
            {
                "title": title,
                "team_id": "TEST-TEAM-1",
                "name": name,
                "other_names": "",
                "series_count": "1",
                "events": "SYNTHETIC Event",
                "first_seen": "2030-01-01",
                "last_seen": "2030-01-01",
            }
            for title, name in (("val", "SYNTHETIC VAL Team"), ("lol", "SYNTHETIC LOL Team"))
        ],
        "players.csv": [
            {
                "title": "val",
                "player_id": "TEST-PLAYER-1",
                "name": "SYNTHETIC Player",
                "other_names": "",
                "latest_team_id": "TEST-TEAM-1",
                "latest_team_name": "SYNTHETIC VAL Team",
                "team_ids": "TEST-TEAM-1",
                "series_count": "1",
                "first_seen": "2030-01-01",
                "last_seen": "2030-01-01",
            }
        ],
        "characters.csv": [
            {
                "title": "val",
                "character_id": "TEST-AGENT-1",
                "name": "SYNTHETIC Agent",
                "games_played": "1",
            }
        ],
        "games.csv": [
            _game_row("1", "true", "true", "0", "TEST-TEAM-1"),
            _game_row("2", "false", "false", "", ""),
        ],
        "rosters.csv": [
            _roster_row("1"),
            _roster_row("2"),
        ],
    }


def _game_row(
    session: str, session_valid: str, finished: str, score: str, winner_team_id: str
) -> dict[str, str]:
    return {
        "title": "val",
        "series_id": "TEST-SERIES-1",
        "game_id": "TEST-GAME-1",
        "game_number": "1",
        "map": "SYNTHETIC Map",
        "patch": "SYNTHETIC Patch",
        "started_at": "2030-01-01T00:00:00Z",
        "finished": finished,
        "winner_team_id": winner_team_id,
        "team1_id": "TEST-TEAM-1",
        "team1_name": "SYNTHETIC VAL Team",
        "team1_side": "attack",
        "team1_score": score,
        "team2_id": "TEST-TEAM-2",
        "team2_name": "SYNTHETIC Opponent",
        "team2_side": "defense",
        "team2_score": "0",
        "session": session,
        "session_valid": session_valid,
    }


def _roster_row(session: str) -> dict[str, str]:
    return {
        "title": "val",
        "series_id": "TEST-SERIES-1",
        "game_id": "TEST-GAME-1",
        "game_number": "1",
        "team_id": "TEST-TEAM-1",
        "team_name": "SYNTHETIC VAL Team",
        "side": "attack",
        "player_id": "TEST-PLAYER-1",
        "player_name": "SYNTHETIC Player",
        "character_id": "TEST-AGENT-1",
        "character_name": "SYNTHETIC Agent",
        "participation_status": "active",
        "session": session,
    }


def _write_catalog(root: Path, tables: dict[str, list[dict[str, str]]]) -> None:
    metadata_dir = root / "meta"
    metadata_dir.mkdir(parents=True, exist_ok=True)
    for filename, headers in HEADERS.items():
        if filename not in tables:
            continue
        with (metadata_dir / filename).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=headers)
            writer.writeheader()
            writer.writerows(tables[filename])


def test_loads_all_metadata_tables_and_namespaces_ids_by_title(tmp_path: Path) -> None:
    _write_catalog(tmp_path, _rows())

    catalog = load_metadata(tmp_path)

    assert catalog.teams[("val", "TEST-TEAM-1")]["name"] == "SYNTHETIC VAL Team"
    assert catalog.teams[("lol", "TEST-TEAM-1")]["name"] == "SYNTHETIC LOL Team"
    assert catalog.players[("val", "TEST-PLAYER-1")]["latest_team_id"] == "TEST-TEAM-1"
    assert catalog.characters[("val", "TEST-AGENT-1")]["name"] == "SYNTHETIC Agent"
    assert catalog.tournaments[("val", "TEST-TOURNAMENT-1")]["stage"] == "SYNTHETIC Stage"


def test_metadata_resolvers_use_stable_ids_and_return_all_tournament_candidates(
    tmp_path: Path,
) -> None:
    tables = _rows()
    duplicate_tournament = dict(tables["tournaments.csv"][0])
    duplicate_tournament["tournament_id"] = "TEST-TOURNAMENT-2"
    tables["tournaments.csv"].append(duplicate_tournament)
    _write_catalog(tmp_path, tables)

    catalog = load_metadata(tmp_path)

    team = catalog.resolve_team("val", "TEST-TEAM-1")
    player = catalog.resolve_player("val", "TEST-PLAYER-1")
    character = catalog.resolve_character("val", "TEST-AGENT-1")
    assert team is not None and team["name"] == "SYNTHETIC VAL Team"
    assert player is not None and player["name"] == "SYNTHETIC Player"
    assert character is not None and character["name"] == "SYNTHETIC Agent"
    assert catalog.resolve_team("unknown", "TEST-TEAM-1") is None
    candidates = catalog.resolve_tournament_candidates("val", "SYNTHETIC Event", "SYNTHETIC Stage")
    assert {candidate["tournament_id"] for candidate in candidates} == {
        "TEST-TOURNAMENT-1",
        "TEST-TOURNAMENT-2",
    }


def test_games_and_rosters_keep_distinct_feed_sessions(tmp_path: Path) -> None:
    _write_catalog(tmp_path, _rows())

    catalog = load_metadata(tmp_path)

    assert catalog.games[("val", "TEST-SERIES-1", "TEST-GAME-1", "1")]["session_valid"] == "true"
    assert catalog.games[("val", "TEST-SERIES-1", "TEST-GAME-1", "2")]["session_valid"] == "false"
    assert catalog.rosters[("val", "TEST-SERIES-1", "TEST-GAME-1", "1", "TEST-PLAYER-1")]
    assert catalog.rosters[("val", "TEST-SERIES-1", "TEST-GAME-1", "2", "TEST-PLAYER-1")]
    assert catalog.games[("val", "TEST-SERIES-1", "TEST-GAME-1", "1")]["team1_score"] == "0"
    assert catalog.games[("val", "TEST-SERIES-1", "TEST-GAME-1", "2")]["winner_team_id"] is None
    assert catalog.row_counts["games.csv"] == 2


def test_duplicate_ids_across_titles_are_allowed_but_duplicate_keys_are_not(
    tmp_path: Path,
) -> None:
    tables = _rows()
    duplicate = dict(tables["teams.csv"][0])
    duplicate["name"] = "SYNTHETIC Duplicate"
    tables["teams.csv"].append(duplicate)
    _write_catalog(tmp_path, tables)

    with pytest.raises(DataIntegrityError) as caught:
        load_metadata(tmp_path)

    assert (caught.value.row_index, caught.value.field) == (2, "team_id")


def test_missing_metadata_table_is_reported(tmp_path: Path) -> None:
    tables = _rows()
    tables.pop("characters.csv")
    _write_catalog(tmp_path, tables)

    with pytest.raises(NotFoundError, match="characters.csv does not exist"):
        load_metadata(tmp_path)


def test_metadata_table_requires_title_for_id_namespacing(tmp_path: Path) -> None:
    tables = _rows()
    tables["teams.csv"] = [
        {field: value for field, value in tables["teams.csv"][0].items() if field != "title"}
    ]
    _write_catalog(tmp_path, tables)

    with pytest.raises(DataIntegrityError, match="title"):
        load_metadata(tmp_path)
