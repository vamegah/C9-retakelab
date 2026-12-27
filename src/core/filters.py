"""Pure, context-preserving VALORANT competition segmentation (FR-34)."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum

from src.core.errors import ValidationError


class FilterDimension(StrEnum):
    COMPETITION = "competition"
    TOURNAMENT = "tournament"
    REGION = "region"
    STAGE = "stage"
    SEASON = "season"
    TEAM = "team"
    PLAYER = "player"
    SERIES = "series"
    MAP = "map"
    AGENT = "agent"
    PATCH = "patch"
    SIDE = "side"


class AvailabilityState(StrEnum):
    AVAILABLE = "available"
    PARTIAL = "partial"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class CompetitionSegment:
    """One source-backed segment retaining identifiers and its display context."""

    series_id: str
    title: str = "val"
    competition_id: str | None = None
    competition_name: str | None = None
    tournament_id: str | None = None
    tournament_name: str | None = None
    stage: str | None = None
    game_id: str | None = None
    session: str | None = None
    session_valid: bool | None = None
    finished: bool | None = None
    team_id: str | None = None
    team_name: str | None = None
    player_id: str | None = None
    player_name: str | None = None
    map_name: str | None = None
    agent_id: str | None = None
    agent_name: str | None = None
    patch: str | None = None
    side: str | None = None

    def __post_init__(self) -> None:
        _require_text(self.series_id, "series_id")
        _require_text(self.title, "title")
        if self.title != "val":
            raise ValidationError("title: competition segments are limited to VALORANT ('val')")
        for field_name in _OPTIONAL_TEXT_FIELDS:
            value = getattr(self, field_name)
            if value is not None:
                _require_text(value, field_name, allow_padding=True)
        for field_name in ("session_valid", "finished"):
            value = getattr(self, field_name)
            if value is not None and not isinstance(value, bool):
                raise ValidationError(f"{field_name}: must be a boolean when present")


@dataclass(frozen=True)
class DimensionAvailability:
    dimension: FilterDimension
    state: AvailabilityState
    records_with_value: int
    records_without_value: int
    reason: str | None


@dataclass(frozen=True)
class SegmentFilterResult:
    segments: tuple[CompetitionSegment, ...]
    requested_dimensions: tuple[FilterDimension, ...]
    applied_dimensions: tuple[FilterDimension, ...]
    dimension_availability: tuple[DimensionAvailability, ...]

    @property
    def unavailable_dimensions(self) -> tuple[DimensionAvailability, ...]:
        return tuple(
            status
            for status in self.dimension_availability
            if status.state is AvailabilityState.UNAVAILABLE
        )

    @property
    def partially_available_dimensions(self) -> tuple[DimensionAvailability, ...]:
        return tuple(
            status
            for status in self.dimension_availability
            if status.state is AvailabilityState.PARTIAL
        )

    @property
    def complete(self) -> bool:
        statuses = {status.dimension: status for status in self.dimension_availability}
        return all(
            dimension in self.applied_dimensions
            and statuses[dimension].state is AvailabilityState.AVAILABLE
            for dimension in self.requested_dimensions
        )


_OPTIONAL_TEXT_FIELDS = (
    "competition_id",
    "competition_name",
    "tournament_id",
    "tournament_name",
    "stage",
    "game_id",
    "session",
    "team_id",
    "team_name",
    "player_id",
    "player_name",
    "map_name",
    "agent_id",
    "agent_name",
    "patch",
    "side",
)

_DIMENSION_FIELDS: Mapping[FilterDimension, str] = {
    FilterDimension.COMPETITION: "competition_id",
    FilterDimension.TOURNAMENT: "tournament_id",
    FilterDimension.STAGE: "stage",
    FilterDimension.TEAM: "team_id",
    FilterDimension.PLAYER: "player_id",
    FilterDimension.SERIES: "series_id",
    FilterDimension.MAP: "map_name",
    FilterDimension.AGENT: "agent_id",
    FilterDimension.PATCH: "patch",
    FilterDimension.SIDE: "side",
}

_UNAVAILABLE_SOURCE_DIMENSIONS: Mapping[FilterDimension, str] = {
    FilterDimension.REGION: (
        "The pinned starter index and metadata do not expose an explicit region field."
    ),
    FilterDimension.SEASON: (
        "The pinned starter index and metadata do not expose an explicit season field."
    ),
}


def _require_text(value: object, field_name: str, *, allow_padding: bool = False) -> None:
    if (
        not isinstance(value, str)
        or not value.strip()
        or (not allow_padding and value.strip() != value)
    ):
        raise ValidationError(f"{field_name}: must be non-empty text")


def _availability(
    segments: tuple[CompetitionSegment, ...],
) -> tuple[DimensionAvailability, ...]:
    statuses: list[DimensionAvailability] = []
    for dimension in FilterDimension:
        if dimension in _UNAVAILABLE_SOURCE_DIMENSIONS:
            statuses.append(
                DimensionAvailability(
                    dimension=dimension,
                    state=AvailabilityState.UNAVAILABLE,
                    records_with_value=0,
                    records_without_value=len(segments),
                    reason=_UNAVAILABLE_SOURCE_DIMENSIONS[dimension],
                )
            )
            continue

        if not segments:
            statuses.append(
                DimensionAvailability(
                    dimension=dimension,
                    state=AvailabilityState.UNAVAILABLE,
                    records_with_value=0,
                    records_without_value=0,
                    reason="No segment records were supplied to assess this dimension.",
                )
            )
            continue

        field_name = _DIMENSION_FIELDS[dimension]
        with_value = sum(getattr(segment, field_name) is not None for segment in segments)
        without_value = len(segments) - with_value
        if with_value == 0:
            state = AvailabilityState.UNAVAILABLE
            reason = "No supplied segment has a value for this source dimension."
        elif without_value:
            state = AvailabilityState.PARTIAL
            reason = "Some supplied segments have no source value for this dimension."
        else:
            state = AvailabilityState.AVAILABLE
            reason = None
        statuses.append(
            DimensionAvailability(
                dimension=dimension,
                state=state,
                records_with_value=with_value,
                records_without_value=without_value,
                reason=reason,
            )
        )
    return tuple(statuses)


def filter_competition_segments(
    segments: Iterable[CompetitionSegment],
    filters: Mapping[FilterDimension, str] | None = None,
) -> SegmentFilterResult:
    """Filter exact source values while reporting dimensions that cannot be applied."""
    materialized = tuple(segments)
    if not all(isinstance(segment, CompetitionSegment) for segment in materialized):
        raise ValidationError("segments: every item must be a CompetitionSegment")
    if filters is None:
        filters = {}
    if not isinstance(filters, Mapping):
        raise ValidationError("filters: must map filter dimensions to exact source values")

    validated_filters: dict[FilterDimension, str] = {}
    for dimension, value in filters.items():
        if not isinstance(dimension, FilterDimension):
            raise ValidationError("filters: keys must be supported FilterDimension values")
        _require_text(value, f"filters.{dimension.value}", allow_padding=True)
        validated_filters[dimension] = value

    requested = tuple(sorted(validated_filters, key=lambda dimension: dimension.value))
    statuses = _availability(materialized)
    statuses_by_dimension = {status.dimension: status for status in statuses}
    applied = tuple(
        dimension
        for dimension in requested
        if statuses_by_dimension[dimension].state is not AvailabilityState.UNAVAILABLE
    )
    filtered = tuple(
        segment
        for segment in materialized
        if all(
            getattr(segment, _DIMENSION_FIELDS[dimension]) == validated_filters[dimension]
            for dimension in applied
        )
    )
    return SegmentFilterResult(
        segments=filtered,
        requested_dimensions=requested,
        applied_dimensions=applied,
        dimension_availability=statuses,
    )
