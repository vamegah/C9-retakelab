"""Optional source-contract check that never prints or persists GRID rows."""

import os
from collections.abc import Mapping
from pathlib import Path

import pytest

from src.adapter.metadata import MetadataRecord, load_metadata
from src.core.eligibility import assess_game, assess_series


@pytest.mark.skipif(
    not os.environ.get("STL_DATA_DIR"),
    reason="set STL_DATA_DIR to the external starter repository for this source-data check",
)
def test_configured_metadata_tables_and_game_sessions_match_contract() -> None:
    data_dir = Path(os.environ["STL_DATA_DIR"]).resolve(strict=True)
    catalog = load_metadata(data_dir)

    assert set(catalog.row_counts) == {
        "tournaments.csv",
        "teams.csv",
        "players.csv",
        "characters.csv",
        "games.csv",
        "rosters.csv",
    }
    assert all(row_count > 0 for row_count in catalog.row_counts.values())
    assert all(key[0] in {"val", "lol"} for key in catalog.teams)
    assert all(key[0] in {"val", "lol"} for key in catalog.players)

    valorant_games: list[MetadataRecord] = [
        row for key, row in catalog.games.items() if key[0] == "val"
    ]
    assert valorant_games

    games_by_series: dict[str, list[Mapping[str, str | None]]] = {}
    for row in valorant_games:
        assessment = assess_game(row)
        games_by_series.setdefault(assessment.series_id, []).append(row)

    series_reports = [assess_series(rows) for rows in games_by_series.values()]
    assert len(series_reports) == len(games_by_series)
    assert sum(report.game_count for report in series_reports) == len(valorant_games)
