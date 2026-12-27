"""Determinism checks for the FR-35–37 pure metric pipeline."""

from dataclasses import asdict

from src.core.ability_metrics import (
    AbilityEventRef,
    AbilitySupplementEvidence,
    join_ability_supplements,
    summarize_ability_usage,
)
from src.core.hashing import canonical_sha256
from src.core.metric_provenance import MetricProvenance, SourceDigest
from src.core.metric_vectors import Vector3
from src.core.player_metrics import (
    PlayerGameSample,
    summarize_agent_performance,
    summarize_player_statistics,
)
from src.core.team_metrics import (
    TeamMapSample,
    TeamRoundSample,
    summarize_team_map_results,
    summarize_team_round_conversion,
    summarize_team_round_results,
)


def test_competitive_metric_summaries_are_deterministic_across_one_hundred_runs() -> None:
    provenance = MetricProvenance(
        series_id="SYNTH-SERIES-1",
        game_id="SYNTH-GAME-1",
        session="1",
        event_ids=("SYNTH-EVENT-1", "SYNTH-EVENT-2"),
        source_digests=(
            SourceDigest("event_feed", "a" * 64),
            SourceDigest("series_index", "b" * 64),
        ),
    )
    team_maps = [
        TeamMapSample(
            team_id="SYNTH-TEAM-1",
            map_name="SYNTH-MAP-1",
            competition="SYNTH-COMPETITION",
            stage="SYNTH-STAGE",
            patch="SYNTH-PATCH",
            game_id="SYNTH-GAME-1",
            won=True,
            eligible=True,
            provenance=provenance,
        )
    ]
    team_rounds = [
        TeamRoundSample(
            team_id="SYNTH-TEAM-1",
            side="attacker",
            map_name="SYNTH-MAP-1",
            competition="SYNTH-COMPETITION",
            stage="SYNTH-STAGE",
            patch="SYNTH-PATCH",
            game_id="SYNTH-GAME-1",
            round_id="SYNTH-ROUND-1",
            won=True,
            completed=True,
            eligible=True,
            provenance=provenance,
        )
    ]
    player_games = [
        PlayerGameSample(
            player_id="SYNTH-PLAYER-1",
            team_id="SYNTH-TEAM-1",
            agent_id="SYNTH-AGENT-1",
            map_name="SYNTH-MAP-1",
            competition="SYNTH-COMPETITION",
            stage="SYNTH-STAGE",
            patch="SYNTH-PATCH",
            game_id="SYNTH-GAME-1",
            participation_status="active",
            eligible=True,
            kills=0,
            deaths=1,
            kill_assists=0,
            plants=1,
            defuses=0,
            map_won=True,
            provenance=provenance,
        )
    ]
    ability_event = AbilityEventRef(
        event_id="SYNTH-EVENT-1",
        series_id="SYNTH-SERIES-1",
        game_id="SYNTH-GAME-1",
        participant_id="SYNTH-PLAYER-1",
        agent_id="SYNTH-AGENT-1",
        occurred_at="2026-01-01T00:00:00.000Z",
        session="1",
        eligible=True,
        reversed=False,
        rolled_back=False,
        provenance=MetricProvenance(
            series_id="SYNTH-SERIES-1",
            game_id="SYNTH-GAME-1",
            session="1",
            event_ids=("SYNTH-EVENT-1",),
            source_digests=(SourceDigest("event_feed", "a" * 64),),
        ),
        competition="SYNTH-COMPETITION",
        stage="SYNTH-STAGE",
        map_name="SYNTH-MAP-1",
        patch="SYNTH-PATCH",
    )
    ability_cast = AbilitySupplementEvidence(
        event_id="SYNTH-EVENT-1",
        series_id="SYNTH-SERIES-1",
        game_id="SYNTH-GAME-1",
        participant_id="SYNTH-PLAYER-1",
        in_grid=True,
        occurred_at="2026-01-01T00:00:00.000Z",
        ability_id="SYNTH-ABILITY-1",
        slot="SYNTH-SLOT",
        charges_consumed=1,
        quality="ok",
        position=Vector3(1.0, 2.0, 3.0),
        aim=Vector3(0.0, 1.0, 0.0),
        velocity=Vector3(0.0, 0.0, 0.0),
        source_sha256="c" * 64,
    )

    hashes = set()
    for _ in range(100):
        ability_join = join_ability_supplements([ability_cast], [ability_event])
        output = {
            "team_maps": [asdict(item) for item in summarize_team_map_results(team_maps)],
            "team_rounds": [asdict(item) for item in summarize_team_round_results(team_rounds)],
            "team_round_conversion": [
                asdict(item) for item in summarize_team_round_conversion(team_rounds)
            ],
            "players": [asdict(item) for item in summarize_player_statistics(player_games)],
            "agents": [asdict(item) for item in summarize_agent_performance(player_games)],
            "abilities": [
                asdict(item) for item in summarize_ability_usage(ability_join.observations)
            ],
        }
        hashes.add(canonical_sha256(output))

    assert len(hashes) == 1
