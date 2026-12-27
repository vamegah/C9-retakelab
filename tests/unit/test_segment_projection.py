"""Synthetic source-to-segment projection tests for FR-34."""

from pathlib import Path

import pytest

from src.adapter.metadata import MetadataCatalog
from src.adapter.segments import build_competition_segments
from src.adapter.series_index import SeriesIndexEntry
from src.core.errors import DataIntegrityError
from src.core.filters import FilterDimension, filter_competition_segments


def _entry(series_id: str, event: str, stage: str) -> SeriesIndexEntry:
    return SeriesIndexEntry(
        series_id=series_id,
        feed_path=Path("val/feed.zst"),
        ability_supplement_path=None,
        event=event,
        stage=stage,
        scheduled_start=None,
        teams=None,
    )


def _catalog() -> MetadataCatalog:
    series_id = "SYNTH-SERIES-1"
    game_id = "SYNTH-GAME-1"
    tournament_rows = {
        ("val", "SYNTH-TOURNAMENT-1"): {
            "title": "val",
            "tournament_id": "SYNTH-TOURNAMENT-1",
            "tournament_name": "SYNTHETIC Stage One A",
            "event": "SYNTHETIC Event One",
            "event_tournament_id": "SYNTH-EVENT-ID-1",
            "stage": "SYNTHETIC Stage One",
        },
        ("val", "SYNTH-TOURNAMENT-2"): {
            "title": "val",
            "tournament_id": "SYNTH-TOURNAMENT-2",
            "tournament_name": "SYNTHETIC Stage One B",
            "event": "SYNTHETIC Event One",
            "event_tournament_id": "SYNTH-EVENT-ID-1",
            "stage": "SYNTHETIC Stage One",
        },
    }
    games = {
        ("val", series_id, game_id, session): {
            "title": "val",
            "series_id": series_id,
            "game_id": game_id,
            "session": session,
            "session_valid": valid,
            "finished": finished,
            "map": "SYNTHETIC Map One",
            "patch": "SYNTHETIC Patch One",
            "team1_id": "SYNTH-TEAM-1",
            "team1_name": "SYNTHETIC Team One",
            "team1_side": "attack",
            "team2_id": "SYNTH-TEAM-2",
            "team2_name": "SYNTHETIC Team Two",
            "team2_side": "defense",
        }
        for session, valid, finished in (("1", "true", "true"), ("2", "false", "false"))
    }
    rosters = {
        ("val", series_id, game_id, session, player_id): {
            "title": "val",
            "series_id": series_id,
            "game_id": game_id,
            "session": session,
            "team_id": "SYNTH-TEAM-1",
            "team_name": "SYNTHETIC Roster Team",
            "side": "attack",
            "player_id": player_id,
            "player_name": "SYNTHETIC Roster Player",
            "character_id": "SYNTH-AGENT-1",
            "character_name": "SYNTHETIC Roster Agent",
        }
        for session, player_id in (("1", "SYNTH-PLAYER-1"), ("2", "SYNTH-PLAYER-2"))
    }
    return MetadataCatalog(
        tournaments=tournament_rows,
        teams={
            ("val", "SYNTH-TEAM-1"): {
                "title": "val",
                "team_id": "SYNTH-TEAM-1",
                "name": "SYNTHETIC Team One",
            }
        },
        players={
            ("val", "SYNTH-PLAYER-1"): {
                "title": "val",
                "player_id": "SYNTH-PLAYER-1",
                "name": "SYNTHETIC Player One",
            },
            ("val", "SYNTH-PLAYER-2"): {
                "title": "val",
                "player_id": "SYNTH-PLAYER-2",
                "name": "SYNTHETIC Player Two",
            },
        },
        characters={
            ("val", "SYNTH-AGENT-1"): {
                "title": "val",
                "character_id": "SYNTH-AGENT-1",
                "name": "SYNTHETIC Agent One",
            }
        },
        games=games,
        rosters=rosters,
        row_counts={},
    )


def test_projection_preserves_ids_sessions_and_source_eligibility() -> None:
    segments = build_competition_segments(
        (
            _entry("SYNTH-SERIES-1", "SYNTHETIC Event One", "SYNTHETIC Stage One"),
            _entry("SYNTH-SERIES-2", "SYNTHETIC Event Two", "SYNTHETIC Stage Two"),
        ),
        _catalog(),
    )

    assert len(segments) == 5
    first, missing_roster_team, second, repeated_missing_roster_team, series_only = segments
    assert (first.series_id, first.game_id, first.session) == (
        "SYNTH-SERIES-1",
        "SYNTH-GAME-1",
        "1",
    )
    assert first.competition_id == "SYNTH-EVENT-ID-1"
    assert first.competition_name == "SYNTHETIC Event One"
    assert first.tournament_id is None
    assert first.tournament_name is None
    assert first.team_id == "SYNTH-TEAM-1"
    assert first.team_name == "SYNTHETIC Team One"
    assert first.player_id == "SYNTH-PLAYER-1"
    assert first.player_name == "SYNTHETIC Player One"
    assert first.agent_id == "SYNTH-AGENT-1"
    assert first.agent_name == "SYNTHETIC Agent One"
    assert first.map_name == "SYNTHETIC Map One"
    assert first.patch == "SYNTHETIC Patch One"
    assert first.session_valid is True and first.finished is True
    assert second.session == "2"
    assert second.session_valid is False and second.finished is False
    assert missing_roster_team.team_id == "SYNTH-TEAM-2"
    assert missing_roster_team.player_id is None
    assert repeated_missing_roster_team.team_id == "SYNTH-TEAM-2"
    assert series_only.series_id == "SYNTH-SERIES-2"
    assert series_only.game_id is None
    assert series_only.competition_name == "SYNTHETIC Event Two"


def test_projection_leaves_ambiguous_parent_event_id_unavailable() -> None:
    catalog = _catalog()
    tournaments = dict(catalog.tournaments)
    tournaments[("val", "SYNTH-TOURNAMENT-2")] = {
        **tournaments[("val", "SYNTH-TOURNAMENT-2")],
        "event_tournament_id": "SYNTH-EVENT-ID-2",
    }
    catalog = MetadataCatalog(
        tournaments=tournaments,
        teams=catalog.teams,
        players=catalog.players,
        characters=catalog.characters,
        games=catalog.games,
        rosters=catalog.rosters,
        row_counts=catalog.row_counts,
    )

    segments = build_competition_segments(
        (_entry("SYNTH-SERIES-1", "SYNTHETIC Event One", "SYNTHETIC Stage One"),),
        catalog,
    )

    assert segments
    assert all(segment.competition_name == "SYNTHETIC Event One" for segment in segments)
    assert all(segment.competition_id is None for segment in segments)
    assert all(segment.tournament_id is None for segment in segments)


def test_projection_preserves_padded_source_labels_without_changing_ids() -> None:
    catalog = _catalog()
    teams = dict(catalog.teams)
    teams[("val", "SYNTH-TEAM-1")] = {
        **teams[("val", "SYNTH-TEAM-1")],
        "name": " SYNTHETIC Team One ",
    }
    games = {key: {**row, "map": " SYNTHETIC Map One "} for key, row in catalog.games.items()}
    catalog = MetadataCatalog(
        tournaments=catalog.tournaments,
        teams=teams,
        players=catalog.players,
        characters=catalog.characters,
        games=games,
        rosters=catalog.rosters,
        row_counts=catalog.row_counts,
    )

    segments = build_competition_segments(
        (_entry("SYNTH-SERIES-1", "SYNTHETIC Event One", "SYNTHETIC Stage One"),),
        catalog,
    )
    player_segment = next(segment for segment in segments if segment.player_id is not None)
    result = filter_competition_segments(
        segments,
        {FilterDimension.MAP: " SYNTHETIC Map One "},
    )

    assert player_segment.team_id == "SYNTH-TEAM-1"
    assert player_segment.team_name == " SYNTHETIC Team One "
    assert result.segments == segments


def test_projection_rejects_game_metadata_outside_authoritative_index() -> None:
    catalog = _catalog()
    with pytest.raises(DataIntegrityError, match="not present in val/series.csv"):
        build_competition_segments((), catalog)


def test_projection_rejects_roster_without_matching_game_session() -> None:
    catalog = _catalog()
    rosters = dict(catalog.rosters)
    rosters[("val", "SYNTH-SERIES-1", "SYNTH-MISSING-GAME", "1", "SYNTH-PLAYER-3")] = {
        "title": "val",
        "series_id": "SYNTH-SERIES-1",
        "game_id": "SYNTH-MISSING-GAME",
        "session": "1",
        "team_id": "SYNTH-TEAM-1",
        "player_id": "SYNTH-PLAYER-3",
    }
    catalog = MetadataCatalog(
        tournaments=catalog.tournaments,
        teams=catalog.teams,
        players=catalog.players,
        characters=catalog.characters,
        games=catalog.games,
        rosters=rosters,
        row_counts=catalog.row_counts,
    )

    with pytest.raises(DataIntegrityError, match="without matching games.csv session"):
        build_competition_segments(
            (_entry("SYNTH-SERIES-1", "SYNTHETIC Event One", "SYNTHETIC Stage One"),),
            catalog,
        )
