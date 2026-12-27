"""GRID event-ID joins and supported ability evidence (FR-37)."""

import pytest

from src.core.ability_metrics import (
    AbilityEventRef,
    AbilitySupplementEvidence,
    join_ability_supplements,
    summarize_ability_round_outcomes,
    summarize_ability_usage,
)
from src.core.errors import DataIntegrityError, ValidationError
from src.core.metric_provenance import MetricProvenance, SourceDigest
from src.core.metric_vectors import Vector3
from src.core.team_metrics import TeamRoundSample


def _provenance(event_id: str) -> MetricProvenance:
    return MetricProvenance(
        series_id="SYNTH-SERIES-1",
        game_id="SYNTH-GAME-1",
        session="1",
        event_ids=(event_id,),
        source_digests=(SourceDigest("event_feed", "c" * 64),),
    )


def _event(
    event_id: str = "SYNTH-EVENT-1",
    *,
    eligible: bool = True,
    reversed: bool = False,
    rolled_back: bool = False,
    team_id: str | None = "SYNTH-TEAM-1",
    round_id: str | None = None,
) -> AbilityEventRef:
    return AbilityEventRef(
        event_id=event_id,
        series_id="SYNTH-SERIES-1",
        game_id="SYNTH-GAME-1",
        participant_id="SYNTH-PLAYER-1",
        agent_id="SYNTH-AGENT-1",
        occurred_at="2026-01-01T00:00:00.000Z",
        session="1",
        eligible=eligible,
        reversed=reversed,
        rolled_back=rolled_back,
        provenance=_provenance(event_id),
        competition="SYNTH-EVENT",
        stage="SYNTH-STAGE",
        map_name="SYNTH-MAP-A",
        patch="SYNTH-PATCH",
        team_id=team_id,
        round_id=round_id,
    )


def _cast(
    event_id: str | None = "SYNTH-EVENT-1",
    *,
    in_grid: bool = True,
    quality: str = "ok",
    player_id: str = "SYNTH-PLAYER-1",
    game_id: str = "SYNTH-GAME-1",
    occurred_at: str = "2026-01-01T00:00:00.000Z",
) -> AbilitySupplementEvidence:
    return AbilitySupplementEvidence(
        event_id=event_id,
        series_id="SYNTH-SERIES-1",
        game_id=game_id,
        participant_id=player_id,
        in_grid=in_grid,
        occurred_at=occurred_at,
        ability_id="SYNTH-ABILITY-1",
        slot="SYNTH-SLOT",
        charges_consumed=1,
        quality=quality,
        position=Vector3(1.0, 2.0, 3.0)
        if quality in {"ok", "missing_after", "missing_before"}
        else None,
        aim=Vector3(0.0, 1.0, 0.0)
        if quality in {"ok", "missing_after", "missing_before"}
        else None,
        velocity=Vector3(0.0, 0.0, 0.0)
        if quality in {"ok", "missing_after", "missing_before"}
        else None,
        source_sha256="d" * 64,
    )


def test_join_uses_event_id_and_preserves_quality_qualified_vectors() -> None:
    joined = join_ability_supplements([_cast()], [_event()])

    assert joined.matched_n == 1
    observation = joined.observations[0]
    assert observation.event_id == "SYNTH-EVENT-1"
    assert observation.map_name == "SYNTH-MAP-A"
    assert observation.position == Vector3(1.0, 2.0, 3.0)
    assert observation.aim == Vector3(0.0, 1.0, 0.0)
    assert observation.velocity == Vector3(0.0, 0.0, 0.0)
    assert summarize_ability_usage(joined.observations)[0].n == 1


def test_join_counts_off_grid_unmatched_and_unusable_event_evidence() -> None:
    joined = join_ability_supplements(
        [
            _cast(in_grid=False, event_id=None),
            _cast(event_id="SYNTH-NO-MATCH"),
            _cast(event_id="SYNTH-REVERSED"),
            _cast(event_id="SYNTH-ROLLED-BACK"),
            _cast(event_id="SYNTH-INELIGIBLE"),
        ],
        [
            _event("SYNTH-REVERSED", reversed=True),
            _event("SYNTH-ROLLED-BACK", rolled_back=True),
            _event("SYNTH-INELIGIBLE", eligible=False),
        ],
    )

    assert joined.matched_n == 0
    assert joined.off_grid_n == 1
    assert joined.unmatched_n == 1
    assert joined.reversed_n == 1
    assert joined.rolled_back_n == 1
    assert joined.ineligible_n == 1
    assert joined.missing_supplement_n == 0


def test_join_reports_grid_events_without_a_supplement_record() -> None:
    joined = join_ability_supplements([], [_event()])

    assert joined.matched_n == 0
    assert joined.missing_supplement_n == 1


def test_non_ok_quality_keeps_cast_count_but_withholds_interpolated_vectors() -> None:
    joined = join_ability_supplements(
        [_cast(quality="gap_exceeded")],
        [_event()],
    )

    assert joined.matched_n == 1
    assert joined.observations[0].position is None
    assert joined.observations[0].aim is None
    assert joined.observations[0].velocity is None
    assert joined.observations[0].quality == "gap_exceeded"


def test_missing_frame_quality_preserves_documented_interpolation_and_label() -> None:
    joined = join_ability_supplements(
        [_cast(quality="missing_after")],
        [_event()],
    )

    assert joined.observations[0].quality == "missing_after"
    assert joined.observations[0].position == Vector3(1.0, 2.0, 3.0)
    assert summarize_ability_usage(joined.observations)[0].quality_counts == (("missing_after", 1),)


@pytest.mark.parametrize(
    "cast",
    [
        _cast(player_id="SYNTH-OTHER-PLAYER"),
        _cast(game_id="SYNTH-OTHER-GAME"),
        _cast(occurred_at="2026-01-01T00:00:01.000Z"),
    ],
)
def test_join_rejects_inconsistent_context_for_a_matched_event(
    cast: AbilitySupplementEvidence,
) -> None:
    with pytest.raises(DataIntegrityError, match="does not match"):
        join_ability_supplements([cast], [_event()])


def test_duplicate_grid_event_ids_are_rejected() -> None:
    with pytest.raises(ValidationError, match="duplicate"):
        join_ability_supplements([_cast()], [_event(), _event()])


def test_ability_round_outcomes_use_distinct_cast_rounds_and_report_n() -> None:
    casts = [
        _cast("SYNTH-EVENT-1"),
        _cast("SYNTH-EVENT-2"),
        _cast("SYNTH-EVENT-3"),
    ]
    events = [
        _event("SYNTH-EVENT-1", round_id="SYNTH-ROUND-1"),
        _event("SYNTH-EVENT-2", round_id="SYNTH-ROUND-1"),
        _event("SYNTH-EVENT-3", round_id="SYNTH-ROUND-2"),
    ]
    rounds = [
        TeamRoundSample(
            team_id="SYNTH-TEAM-1",
            side="attacker",
            map_name="SYNTH-MAP-A",
            competition="SYNTH-EVENT",
            stage="SYNTH-STAGE",
            patch="SYNTH-PATCH",
            game_id="SYNTH-GAME-1",
            round_id="SYNTH-ROUND-1",
            won=True,
            completed=True,
            eligible=True,
            provenance=_provenance("SYNTH-ROUND-EVENT-1"),
        ),
        TeamRoundSample(
            team_id="SYNTH-TEAM-1",
            side="defender",
            map_name="SYNTH-MAP-A",
            competition="SYNTH-EVENT",
            stage="SYNTH-STAGE",
            patch="SYNTH-PATCH",
            game_id="SYNTH-GAME-1",
            round_id="SYNTH-ROUND-2",
            won=False,
            completed=True,
            eligible=True,
            provenance=_provenance("SYNTH-ROUND-EVENT-2"),
        ),
    ]
    observations = join_ability_supplements(casts, events).observations

    report = summarize_ability_round_outcomes(observations, rounds)

    assert len(report.summaries) == 1
    result = report.summaries[0]
    assert (result.rounds_with_cast_n, result.rounds_won, result.n) == (2, 1, 2)
    assert result.observed_round_win_rate == 0.5


def test_ability_round_outcomes_report_unavailable_and_unmatched_rounds() -> None:
    events = [
        _event("SYNTH-NO-ROUND", round_id=None),
        _event("SYNTH-NO-TEAM", team_id=None, round_id="SYNTH-ROUND-2"),
        _event("SYNTH-NO-OUTCOME", round_id="SYNTH-ROUND-3"),
    ]
    observations = join_ability_supplements(
        [
            _cast("SYNTH-NO-ROUND"),
            _cast("SYNTH-NO-TEAM"),
            _cast("SYNTH-NO-OUTCOME"),
        ],
        events,
    ).observations

    report = summarize_ability_round_outcomes(observations, [])

    assert report.round_id_unavailable_n == 1
    assert report.team_id_unavailable_n == 1
    assert report.unmatched_round_n == 1
