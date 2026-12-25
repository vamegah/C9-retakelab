"""Pure session and result eligibility checks using synthetic metadata rows."""

import pytest

from src.core.eligibility import (
    ExclusionReason,
    assess_game,
    assess_series,
)
from src.core.errors import DataIntegrityError, ValidationError


def _game_row(
    *,
    game_id: str = "TEST-GAME-1",
    session: str = "1",
    session_valid: str | None = "true",
    finished: str | None = "true",
    title: str = "val",
) -> dict[str, str | None]:
    return {
        "title": title,
        "series_id": "TEST-SERIES-1",
        "game_id": game_id,
        "session": session,
        "session_valid": session_valid,
        "finished": finished,
    }


def test_valid_finished_session_is_eligible() -> None:
    assessment = assess_game(_game_row())

    assert assessment.eligible
    assert assessment.session_valid
    assert assessment.finished
    assert assessment.exclusion_reasons == ()


def test_invalid_session_is_excluded_from_result_metrics() -> None:
    assessment = assess_game(_game_row(session_valid="false"))

    assert not assessment.eligible
    assert assessment.exclusion_reasons == (ExclusionReason.INVALID_SESSION,)


def test_unfinished_game_is_excluded_and_marked_incomplete() -> None:
    assessment = assess_game(_game_row(finished="false"))

    assert not assessment.eligible
    assert not assessment.finished
    assert assessment.exclusion_reasons == (ExclusionReason.INCOMPLETE_GAME,)


def test_invalid_and_incomplete_reasons_are_both_preserved() -> None:
    assessment = assess_game(_game_row(session_valid="false", finished="false"))

    assert assessment.exclusion_reasons == (
        ExclusionReason.INVALID_SESSION,
        ExclusionReason.INCOMPLETE_GAME,
    )


def test_multiple_sessions_are_assessed_independently() -> None:
    series = assess_series(
        [
            _game_row(session="1", session_valid="true", finished="true"),
            _game_row(session="2", session_valid="false", finished="false"),
        ]
    )

    assert series.game_count == 2
    assert series.eligible_game_count == 1
    assert series.excluded_game_count == 1
    assert not series.complete
    assert not series.fully_excluded
    assert series.exclusion_reasons == (
        ExclusionReason.INVALID_SESSION,
        ExclusionReason.INCOMPLETE_GAME,
    )


def test_fully_excluded_series_records_all_reasons() -> None:
    series = assess_series(
        [
            _game_row(session="1", session_valid="false", finished="true"),
            _game_row(session="2", session_valid="true", finished="false"),
        ]
    )

    assert series.fully_excluded
    assert series.eligible_game_count == 0
    assert series.exclusion_reasons == (
        ExclusionReason.INVALID_SESSION,
        ExclusionReason.INCOMPLETE_GAME,
    )


@pytest.mark.parametrize(
    "field", ["title", "series_id", "game_id", "session", "session_valid", "finished"]
)
def test_missing_required_metadata_is_not_treated_as_zero_or_valid(field: str) -> None:
    row = _game_row()
    row[field] = None

    with pytest.raises(DataIntegrityError) as caught:
        assess_game(row)

    assert caught.value.field == field


@pytest.mark.parametrize("value", ["", "yes", "0", " true"])
def test_unknown_boolean_values_are_rejected(value: str) -> None:
    with pytest.raises(DataIntegrityError) as caught:
        assess_game(_game_row(session_valid=value))

    assert caught.value.field == "session_valid"


def test_non_valorant_rows_are_not_mixed_into_valorant_results() -> None:
    with pytest.raises(ValidationError, match="title: result eligibility"):
        assess_game(_game_row(title="lol"))


def test_series_rows_must_belong_to_one_series() -> None:
    other_series = _game_row(game_id="TEST-GAME-2")
    other_series["series_id"] = "TEST-SERIES-2"

    with pytest.raises(ValidationError, match="exactly one series"):
        assess_series([_game_row(), other_series])


def test_series_cannot_be_assessed_without_source_game_rows() -> None:
    with pytest.raises(ValidationError, match="at least one source game"):
        assess_series([])
