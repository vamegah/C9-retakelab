"""Offline synthetic tests for competition segmentation (FR-34)."""

from dataclasses import asdict

import pytest

from src.core.errors import ValidationError
from src.core.filters import (
    AvailabilityState,
    CompetitionSegment,
    FilterDimension,
    filter_competition_segments,
)
from src.core.hashing import canonical_sha256


def _segments() -> tuple[CompetitionSegment, CompetitionSegment]:
    return (
        CompetitionSegment(
            series_id="SYNTH-SERIES-1",
            competition_id="SYNTH-EVENT-1",
            competition_name="SYNTHETIC Event One",
            tournament_id="SYNTH-TOURNAMENT-1",
            tournament_name="SYNTHETIC Stage One",
            stage="SYNTHETIC Stage One",
            game_id="SYNTH-GAME-1",
            team_id="SYNTH-TEAM-1",
            team_name="SYNTHETIC Team One",
            player_id="SYNTH-PLAYER-1",
            player_name="SYNTHETIC Player One",
            map_name="SYNTHETIC Map One",
            agent_id="SYNTH-AGENT-1",
            agent_name="SYNTHETIC Agent One",
            patch="SYNTHETIC-PATCH-1",
            side="attack",
        ),
        CompetitionSegment(
            series_id="SYNTH-SERIES-2",
            competition_id="SYNTH-EVENT-2",
            competition_name="SYNTHETIC Event Two",
            tournament_id="SYNTH-TOURNAMENT-2",
            tournament_name="SYNTHETIC Stage Two",
            stage="SYNTHETIC Stage Two",
            game_id="SYNTH-GAME-2",
            team_id="SYNTH-TEAM-2",
            team_name="SYNTHETIC Team Two",
            player_id="SYNTH-PLAYER-2",
            player_name="SYNTHETIC Player Two",
            map_name="SYNTHETIC Map Two",
            agent_id="SYNTH-AGENT-2",
            agent_name="SYNTHETIC Agent Two",
            patch="SYNTHETIC-PATCH-2",
            side="defense",
        ),
    )


@pytest.mark.parametrize(
    ("dimension", "value"),
    (
        (FilterDimension.COMPETITION, "SYNTH-EVENT-2"),
        (FilterDimension.TOURNAMENT, "SYNTH-TOURNAMENT-2"),
        (FilterDimension.STAGE, "SYNTHETIC Stage Two"),
        (FilterDimension.TEAM, "SYNTH-TEAM-2"),
        (FilterDimension.PLAYER, "SYNTH-PLAYER-2"),
        (FilterDimension.SERIES, "SYNTH-SERIES-2"),
        (FilterDimension.MAP, "SYNTHETIC Map Two"),
        (FilterDimension.AGENT, "SYNTH-AGENT-2"),
        (FilterDimension.PATCH, "SYNTHETIC-PATCH-2"),
        (FilterDimension.SIDE, "defense"),
    ),
)
def test_each_source_supported_dimension_filters_exact_values(
    dimension: FilterDimension, value: str
) -> None:
    first, second = _segments()

    result = filter_competition_segments(
        (first, second),
        {dimension: value},
    )

    assert result.segments == (second,)
    assert result.applied_dimensions == (dimension,)
    assert result.complete


def test_combined_filters_preserve_stable_ids_and_full_competition_context() -> None:
    first, second = _segments()

    result = filter_competition_segments(
        (first, second),
        {
            FilterDimension.COMPETITION: "SYNTH-EVENT-1",
            FilterDimension.MAP: "SYNTHETIC Map One",
            FilterDimension.PLAYER: "SYNTH-PLAYER-1",
        },
    )

    assert result.segments == (first,)
    assert result.segments[0] is first
    assert result.segments[0].series_id == "SYNTH-SERIES-1"
    assert result.segments[0].competition_id == "SYNTH-EVENT-1"
    assert result.segments[0].tournament_id == "SYNTH-TOURNAMENT-1"
    assert result.segments[0].team_id == "SYNTH-TEAM-1"
    assert result.segments[0].player_id == "SYNTH-PLAYER-1"
    assert result.segments[0].agent_id == "SYNTH-AGENT-1"
    assert result.segments[0].competition_name == "SYNTHETIC Event One"
    assert result.segments[0].tournament_name == "SYNTHETIC Stage One"


def test_region_and_season_are_reported_unavailable_without_silently_filtering() -> None:
    segments = _segments()

    result = filter_competition_segments(
        segments,
        {FilterDimension.REGION: "SYNTH-REGION", FilterDimension.SEASON: "SYNTH-SEASON"},
    )

    unavailable = {status.dimension: status for status in result.unavailable_dimensions}
    assert result.segments == segments
    assert not result.complete
    assert result.applied_dimensions == ()
    assert set(unavailable) == {FilterDimension.REGION, FilterDimension.SEASON}
    assert all(status.reason for status in unavailable.values())


def test_missing_source_values_are_reported_as_partial_and_unavailable() -> None:
    first, second = _segments()
    incomplete = CompetitionSegment(
        series_id=second.series_id,
        competition_id=second.competition_id,
        competition_name=second.competition_name,
        stage=second.stage,
        game_id=second.game_id,
        team_id=second.team_id,
        team_name=second.team_name,
        player_id=second.player_id,
        player_name=second.player_name,
        map_name=second.map_name,
        patch=second.patch,
        side=second.side,
    )

    result = filter_competition_segments(
        (first, incomplete),
        {FilterDimension.TOURNAMENT: "SYNTH-TOURNAMENT-1"},
    )

    statuses = {status.dimension: status for status in result.dimension_availability}
    assert result.segments == (first,)
    assert not result.complete
    assert statuses[FilterDimension.TOURNAMENT].state is AvailabilityState.PARTIAL
    assert statuses[FilterDimension.TOURNAMENT].records_with_value == 1
    assert statuses[FilterDimension.TOURNAMENT].records_without_value == 1
    assert statuses[FilterDimension.AGENT].state is AvailabilityState.PARTIAL
    assert statuses[FilterDimension.REGION].state is AvailabilityState.UNAVAILABLE
    assert {status.dimension for status in result.partially_available_dimensions} == {
        FilterDimension.TOURNAMENT,
        FilterDimension.AGENT,
    }


def test_empty_input_reports_requested_dimension_unavailable() -> None:
    result = filter_competition_segments((), {FilterDimension.TEAM: "SYNTH-TEAM-1"})

    assert result.segments == ()
    assert result.applied_dimensions == ()
    assert not result.complete
    unavailable = {status.dimension for status in result.unavailable_dimensions}
    assert FilterDimension.TEAM in unavailable


def test_dimension_missing_from_every_segment_is_not_applied() -> None:
    segment = CompetitionSegment(series_id="SYNTH-SERIES-1")

    result = filter_competition_segments(
        (segment,),
        {FilterDimension.TOURNAMENT: "SYNTH-TOURNAMENT-1"},
    )

    unavailable = {status.dimension: status for status in result.unavailable_dimensions}
    assert result.segments == (segment,)
    assert result.applied_dimensions == ()
    assert not result.complete
    assert unavailable[FilterDimension.TOURNAMENT].records_with_value == 0
    assert unavailable[FilterDimension.TOURNAMENT].records_without_value == 1


def test_no_filter_returns_original_segments_and_is_complete() -> None:
    segments = _segments()

    result = filter_competition_segments(segments)

    assert result.segments == segments
    assert result.complete


def test_filter_input_rejects_nonmapping_and_nonsegment_records() -> None:
    segment = _segments()[0]

    with pytest.raises(ValidationError, match="every item"):
        filter_competition_segments((object(),))  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="must map filter dimensions"):
        filter_competition_segments((segment,), [])  # type: ignore[arg-type]


def test_filters_are_deterministic_across_one_hundred_runs() -> None:
    segments = _segments()
    query = {
        FilterDimension.COMPETITION: "SYNTH-EVENT-2",
        FilterDimension.TEAM: "SYNTH-TEAM-2",
    }

    hashes = {
        canonical_sha256(asdict(filter_competition_segments(segments, query))) for _ in range(100)
    }

    assert len(hashes) == 1


def test_segment_validation_rejects_nontext_series_identifier() -> None:
    with pytest.raises(ValidationError):
        CompetitionSegment(series_id=123)  # type: ignore[arg-type]


def test_filter_input_rejects_unknown_dimensions_and_blank_values() -> None:
    segment = _segments()[0]

    with pytest.raises(ValidationError, match="keys must be supported"):
        filter_competition_segments((segment,), {"series": "SYNTH-SERIES-1"})  # type: ignore[dict-item]
    with pytest.raises(ValidationError, match="non-empty text"):
        filter_competition_segments((segment,), {FilterDimension.SERIES: " "})


def test_segment_validation_rejects_non_val_title_and_untrimmed_ids() -> None:
    with pytest.raises(ValidationError, match="limited to VALORANT"):
        CompetitionSegment(series_id="SYNTH-SERIES-1", title="lol")
    with pytest.raises(ValidationError, match="series_id"):
        CompetitionSegment(series_id=" SYNTH-SERIES-1 ")
