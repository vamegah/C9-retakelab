"""Eligibility-aware team and round metrics (FR-35)."""

import pytest

from src.core.errors import ValidationError
from src.core.metric_provenance import MetricProvenance, SourceDigest
from src.core.team_metrics import (
    TeamMapSample,
    TeamRoundSample,
    summarize_team_map_results,
    summarize_team_round_conversion,
    summarize_team_round_results,
    team_metric_availability,
)


def _provenance(game_id: str, suffix: str) -> MetricProvenance:
    return MetricProvenance(
        series_id="SYNTH-SERIES-1",
        game_id=game_id,
        session="1",
        event_ids=(f"SYNTH-EVENT-{suffix}",),
        source_digests=(SourceDigest("event_feed", "a" * 64),),
    )


def _map_sample(game_id: str, *, won: bool | None, eligible: bool = True) -> TeamMapSample:
    return TeamMapSample(
        team_id="SYNTH-TEAM-1",
        map_name="SYNTH-MAP-A",
        competition="SYNTH-EVENT",
        stage="SYNTH-STAGE",
        patch="SYNTH-PATCH",
        game_id=game_id,
        won=won,
        eligible=eligible,
        provenance=_provenance(game_id, game_id),
    )


def test_map_win_rate_uses_only_eligible_games_with_known_results() -> None:
    summaries = summarize_team_map_results(
        [
            _map_sample("SYNTH-GAME-1", won=True),
            _map_sample("SYNTH-GAME-2", won=False),
            _map_sample("SYNTH-GAME-3", won=None),
            _map_sample("SYNTH-GAME-4", won=True, eligible=False),
        ]
    )

    assert len(summaries) == 1
    result = summaries[0]
    assert (result.wins, result.maps, result.n, result.missing_result_n) == (1, 2, 2, 1)
    assert result.win_rate == 0.5
    assert {item.game_id for item in result.provenance} == {
        "SYNTH-GAME-1",
        "SYNTH-GAME-2",
        "SYNTH-GAME-3",
    }


def test_map_results_keep_competition_and_stage_as_group_context() -> None:
    first = _map_sample("SYNTH-GAME-1", won=True)
    second = TeamMapSample(
        **{
            **first.__dict__,
            "game_id": "SYNTH-GAME-2",
            "competition": "SYNTH-OTHER-EVENT",
            "provenance": _provenance("SYNTH-GAME-2", "2"),
        }
    )
    third = TeamMapSample(
        **{
            **first.__dict__,
            "game_id": "SYNTH-GAME-3",
            "patch": "SYNTH-PATCH-2",
            "provenance": _provenance("SYNTH-GAME-3", "3"),
        }
    )

    summaries = summarize_team_map_results([first, second, third])

    assert len(summaries) == 3
    assert {result.competition for result in summaries} == {
        "SYNTH-EVENT",
        "SYNTH-OTHER-EVENT",
    }
    assert {result.patch for result in summaries} == {"SYNTH-PATCH", "SYNTH-PATCH-2"}


def test_map_result_rejects_duplicate_team_game_support() -> None:
    sample = _map_sample("SYNTH-GAME-1", won=True)

    with pytest.raises(ValidationError, match="duplicate"):
        summarize_team_map_results([sample, sample])


def test_round_win_rates_are_grouped_by_side_and_exclude_incomplete_rounds() -> None:
    def sample(
        round_id: str, side: str, won: bool | None, *, completed: bool = True
    ) -> TeamRoundSample:
        return TeamRoundSample(
            team_id="SYNTH-TEAM-1",
            side=side,
            map_name="SYNTH-MAP-A",
            competition="SYNTH-EVENT",
            stage="SYNTH-STAGE",
            patch="SYNTH-PATCH",
            game_id="SYNTH-GAME-1",
            round_id=round_id,
            won=won,
            completed=completed,
            eligible=True,
            provenance=_provenance("SYNTH-GAME-1", round_id),
        )

    summaries = summarize_team_round_results(
        [
            sample("SYNTH-R1", "attacker", True),
            sample("SYNTH-R2", "attacker", False),
            sample("SYNTH-R3", "defender", True),
            sample("SYNTH-R4", "defender", None),
            sample("SYNTH-R5", "attacker", True, completed=False),
        ]
    )

    assert [(result.side, result.rounds_won, result.rounds, result.n) for result in summaries] == [
        ("attacker", 1, 2, 2),
        ("defender", 1, 1, 1),
    ]
    assert [result.win_rate for result in summaries] == [0.5, 1.0]


def test_unsupported_team_metrics_are_explicitly_unavailable() -> None:
    statuses = {item.metric_id: item for item in team_metric_availability()}

    assert statuses["pistol_round_performance"].available is False
    assert statuses["economy_eco_performance"].available is False
    assert statuses["round_conversion"].available is True
    assert all(status.reason for status in statuses.values() if not status.available)


def test_round_conversion_uses_completed_eligible_rounds_even_without_side() -> None:
    def sample(
        round_id: str,
        side: str | None,
        won: bool | None,
        *,
        completed: bool = True,
        eligible: bool = True,
    ) -> TeamRoundSample:
        return TeamRoundSample(
            team_id="SYNTH-TEAM-1",
            side=side,
            map_name="SYNTH-MAP-A",
            competition="SYNTH-EVENT",
            stage="SYNTH-STAGE",
            patch="SYNTH-PATCH",
            game_id="SYNTH-GAME-1",
            round_id=round_id,
            won=won,
            completed=completed,
            eligible=eligible,
            provenance=_provenance("SYNTH-GAME-1", round_id),
        )

    samples = [
        sample("SYNTH-R1", "attacker", True),
        sample("SYNTH-R2", "defender", False),
        sample("SYNTH-R3", None, True),
        sample("SYNTH-R4", None, None),
        sample("SYNTH-R5", "attacker", True, completed=False),
        sample("SYNTH-R6", "defender", True, eligible=False),
    ]

    conversion = summarize_team_round_conversion(samples)
    side_metrics = summarize_team_round_results(samples)

    assert len(conversion) == 1
    assert (
        conversion[0].rounds_won,
        conversion[0].rounds,
        conversion[0].n,
        conversion[0].missing_result_n,
    ) == (2, 3, 3, 1)
    assert conversion[0].conversion_rate == 2 / 3
    assert sum(result.n for result in side_metrics) == 2
