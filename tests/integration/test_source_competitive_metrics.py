"""Bounded real-source checks for team, player, and ability metric evidence (FR-35–37)."""

import os
from pathlib import Path

import pytest

from src.adapter.ability_supplements import read_ability_supplements
from src.adapter.competitive_metrics import project_series_competitive_evidence
from src.adapter.metadata import load_metadata
from src.adapter.series_index import read_series_index
from src.core.ability_metrics import (
    join_ability_supplements,
    summarize_ability_round_outcomes,
)
from src.core.eligibility import assess_game
from src.core.player_metrics import summarize_agent_performance, summarize_player_statistics
from src.core.team_metrics import (
    summarize_team_map_results,
    summarize_team_round_conversion,
    summarize_team_round_results,
)


@pytest.mark.skipif(
    not os.environ.get("STL_DATA_DIR"),
    reason="set STL_DATA_DIR to the external starter repository for this source-data check",
)
def test_one_dynamic_eligible_series_projects_real_competitive_evidence() -> None:
    data_dir = Path(os.environ["STL_DATA_DIR"]).resolve(strict=True)
    catalog = load_metadata(data_dir)
    eligible_series_ids = {
        eligibility.series_id
        for row in catalog.games.values()
        if row.get("title") == "val" and (eligibility := assess_game(row)).eligible
    }
    entry = next(
        entry
        for entry in read_series_index(data_dir)
        if entry.series_id in eligible_series_ids
        and entry.ability_supplement_path is not None
        and entry.feed_path.is_file()
        and entry.ability_supplement_path.is_file()
    )

    evidence = project_series_competitive_evidence(data_dir, entry, catalog)
    supplements = tuple(read_ability_supplements(data_dir, entry))
    joined = join_ability_supplements(supplements, evidence.ability_events)
    ability_rounds = summarize_ability_round_outcomes(joined.observations, evidence.team_rounds)
    accounted_supplements = (
        joined.matched_n
        + joined.off_grid_n
        + joined.missing_event_id_n
        + joined.unmatched_n
        + joined.reversed_n
        + joined.rolled_back_n
        + joined.ineligible_n
    )

    assert evidence.series_id == entry.series_id
    assert evidence.team_maps
    assert evidence.player_games
    assert any(event.round_id is not None for event in evidence.ability_events)
    completed_round_keys = {(sample.game_id, sample.round_id) for sample in evidence.team_rounds}
    assert any(
        event.round_id is not None and (event.game_id, event.round_id) in completed_round_keys
        for event in evidence.ability_events
    )
    assert all(sample.eligible for sample in evidence.team_maps)
    assert all(sample.eligible for sample in evidence.team_rounds)
    assert all(sample.eligible for sample in evidence.player_games)
    assert all(
        {digest.source for digest in sample.provenance.source_digests}
        >= {"event_feed", "games_metadata"}
        for sample in evidence.team_maps
    )
    assert all(
        "rosters_metadata" in {digest.source for digest in sample.provenance.source_digests}
        for sample in evidence.player_games
    )
    assert accounted_supplements == len(supplements)
    assert joined.matched_n > 0
    assert ability_rounds.summaries
    assert all(summary.n > 0 for summary in ability_rounds.summaries)
    assert all(len(sample.provenance.source_dataset_sha256) == 64 for sample in evidence.team_maps)
    assert summarize_team_map_results(evidence.team_maps)
    assert summarize_team_round_results(evidence.team_rounds)
    assert summarize_team_round_conversion(evidence.team_rounds)
    assert summarize_player_statistics(evidence.player_games)
    assert summarize_agent_performance(evidence.player_games)
