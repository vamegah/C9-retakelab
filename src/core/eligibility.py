"""Pure eligibility and completeness classification for GRID game sessions (FR-30)."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum

from src.core.errors import DataIntegrityError, ValidationError


class ExclusionReason(StrEnum):
    INVALID_SESSION = "INVALID_SESSION"
    INCOMPLETE_GAME = "INCOMPLETE_GAME"


@dataclass(frozen=True)
class GameEligibility:
    title: str
    series_id: str
    game_id: str
    session: str
    session_valid: bool
    finished: bool
    eligible: bool
    exclusion_reasons: tuple[ExclusionReason, ...]


@dataclass(frozen=True)
class SeriesEligibility:
    title: str
    series_id: str
    game_count: int
    eligible_game_count: int
    excluded_game_count: int
    complete: bool
    fully_excluded: bool
    exclusion_reasons: tuple[ExclusionReason, ...]


def _required_text(row: Mapping[str, str | None], field: str) -> str:
    value = row.get(field)
    if value is None or not value or value.strip() != value:
        raise DataIntegrityError(
            f"games.csv: {field} must be present and non-empty",
            field=field,
        )
    return value


def _required_boolean(row: Mapping[str, str | None], field: str) -> bool:
    value = _required_text(row, field).casefold()
    if value == "true":
        return True
    if value == "false":
        return False
    raise DataIntegrityError(
        f"games.csv: {field} must be 'true' or 'false'",
        field=field,
    )


def assess_game(row: Mapping[str, str | None]) -> GameEligibility:
    """Classify one metadata game row; invalid or unfinished results are ineligible."""
    title = _required_text(row, "title")
    if title != "val":
        raise ValidationError("title: result eligibility is limited to VALORANT rows")

    series_id = _required_text(row, "series_id")
    game_id = _required_text(row, "game_id")
    session = _required_text(row, "session")
    session_valid = _required_boolean(row, "session_valid")
    finished = _required_boolean(row, "finished")

    reasons: list[ExclusionReason] = []
    if not session_valid:
        reasons.append(ExclusionReason.INVALID_SESSION)
    if not finished:
        reasons.append(ExclusionReason.INCOMPLETE_GAME)

    return GameEligibility(
        title=title,
        series_id=series_id,
        game_id=game_id,
        session=session,
        session_valid=session_valid,
        finished=finished,
        eligible=not reasons,
        exclusion_reasons=tuple(reasons),
    )


def assess_series(rows: Iterable[Mapping[str, str | None]]) -> SeriesEligibility:
    """Summarize source-reported game completeness and exclusions for one series."""
    games = tuple(assess_game(row) for row in rows)
    if not games:
        raise ValidationError("series: at least one source game row is required")

    series_keys = {(game.title, game.series_id) for game in games}
    if len(series_keys) != 1:
        raise ValidationError("series: input rows must belong to exactly one series")

    game_keys = {(game.game_id, game.session) for game in games}
    if len(game_keys) != len(games):
        raise DataIntegrityError("games.csv: duplicate game/session rows", field="game_id")

    eligible_game_count = sum(game.eligible for game in games)
    exclusion_reasons = tuple(
        reason
        for reason in ExclusionReason
        if any(reason in game.exclusion_reasons for game in games)
    )
    first = games[0]
    return SeriesEligibility(
        title=first.title,
        series_id=first.series_id,
        game_count=len(games),
        eligible_game_count=eligible_game_count,
        excluded_game_count=len(games) - eligible_game_count,
        complete=all(game.finished for game in games),
        fully_excluded=eligible_game_count == 0,
        exclusion_reasons=exclusion_reasons,
    )
