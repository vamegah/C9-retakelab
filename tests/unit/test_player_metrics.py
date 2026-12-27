"""Eligibility-aware player and agent metrics (FR-36)."""

from src.core.metric_provenance import MetricProvenance, SourceDigest
from src.core.player_metrics import (
    PlayerGameSample,
    summarize_agent_performance,
    summarize_player_statistics,
)


def _sample(
    game_id: str,
    *,
    kills: int | None,
    deaths: int | None,
    kill_assists: int | None,
    plants: int | None,
    defuses: int | None,
    map_won: bool | None,
    participation_status: str = "active",
    eligible: bool = True,
    agent_id: str | None = "SYNTH-AGENT-1",
    patch: str = "SYNTH-PATCH",
) -> PlayerGameSample:
    return PlayerGameSample(
        player_id="SYNTH-PLAYER-1",
        team_id="SYNTH-TEAM-1",
        agent_id=agent_id,
        map_name="SYNTH-MAP-A",
        competition="SYNTH-EVENT",
        stage="SYNTH-STAGE",
        patch=patch,
        game_id=game_id,
        participation_status=participation_status,
        eligible=eligible,
        kills=kills,
        deaths=deaths,
        kill_assists=kill_assists,
        plants=plants,
        defuses=defuses,
        map_won=map_won,
        provenance=MetricProvenance(
            series_id="SYNTH-SERIES-1",
            game_id=game_id,
            session="1",
            event_ids=(f"SYNTH-EVENT-{game_id}",),
            source_digests=(SourceDigest("event_feed", "b" * 64),),
        ),
    )


def test_player_counts_preserve_zero_and_do_not_fill_missing_values() -> None:
    results = summarize_player_statistics(
        [
            _sample(
                "SYNTH-GAME-1",
                kills=0,
                deaths=1,
                kill_assists=None,
                plants=0,
                defuses=None,
                map_won=True,
            ),
            _sample(
                "SYNTH-GAME-2",
                kills=None,
                deaths=2,
                kill_assists=0,
                plants=None,
                defuses=0,
                map_won=False,
            ),
            _sample(
                "SYNTH-GAME-3",
                kills=50,
                deaths=50,
                kill_assists=50,
                plants=50,
                defuses=50,
                map_won=True,
                participation_status="inactive",
            ),
        ]
    )

    assert len(results) == 1
    result = results[0]
    assert (result.kills, result.kills_n) == (0, 1)
    assert (result.deaths, result.deaths_n) == (3, 2)
    assert (result.kill_assists, result.kill_assists_n) == (0, 1)
    assert (result.plants, result.plants_n) == (0, 1)
    assert (result.defuses, result.defuses_n) == (0, 1)
    assert result.eligible_games == 2


def test_player_statistics_exclude_invalid_or_unfinished_sessions() -> None:
    results = summarize_player_statistics(
        [
            _sample(
                "SYNTH-GAME-1",
                kills=3,
                deaths=2,
                kill_assists=1,
                plants=0,
                defuses=0,
                map_won=True,
            ),
            _sample(
                "SYNTH-GAME-2",
                kills=99,
                deaths=99,
                kill_assists=99,
                plants=99,
                defuses=99,
                map_won=True,
                eligible=False,
            ),
        ]
    )

    assert results[0].kills == 3
    assert results[0].eligible_games == 1


def test_agent_performance_uses_active_eligible_selections_and_known_map_results() -> None:
    results = summarize_agent_performance(
        [
            _sample(
                "SYNTH-GAME-1",
                kills=1,
                deaths=1,
                kill_assists=1,
                plants=0,
                defuses=0,
                map_won=True,
            ),
            _sample(
                "SYNTH-GAME-2",
                kills=1,
                deaths=1,
                kill_assists=1,
                plants=0,
                defuses=0,
                map_won=False,
            ),
            _sample(
                "SYNTH-GAME-3",
                kills=1,
                deaths=1,
                kill_assists=1,
                plants=0,
                defuses=0,
                map_won=None,
            ),
            _sample(
                "SYNTH-GAME-4",
                kills=1,
                deaths=1,
                kill_assists=1,
                plants=0,
                defuses=0,
                map_won=True,
                participation_status="inactive",
            ),
        ]
    )

    assert len(results) == 1
    result = results[0]
    assert (result.selections_n, result.maps_n, result.map_wins) == (3, 2, 1)
    assert result.map_win_rate == 0.5


def test_missing_agent_identity_is_not_emitted_as_an_agent_selection() -> None:
    sample = _sample(
        "SYNTH-GAME-1",
        kills=1,
        deaths=0,
        kill_assists=0,
        plants=0,
        defuses=0,
        map_won=True,
        agent_id=None,
    )

    assert summarize_agent_performance([sample]) == ()


def test_player_summaries_do_not_pool_different_patches() -> None:
    results = summarize_player_statistics(
        [
            _sample(
                "SYNTH-GAME-1",
                kills=1,
                deaths=0,
                kill_assists=0,
                plants=0,
                defuses=0,
                map_won=True,
            ),
            _sample(
                "SYNTH-GAME-2",
                kills=2,
                deaths=0,
                kill_assists=0,
                plants=0,
                defuses=0,
                map_won=True,
                patch="SYNTH-PATCH-2",
            ),
        ]
    )

    assert len(results) == 2
    assert {result.patch for result in results} == {"SYNTH-PATCH", "SYNTH-PATCH-2"}
