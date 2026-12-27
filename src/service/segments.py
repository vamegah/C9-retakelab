"""Strict FR-34 filter request and response models."""

from dataclasses import asdict

from pydantic import BaseModel, ConfigDict, Field, StrictStr, field_validator

from src.core.filters import (
    AvailabilityState,
    CompetitionSegment,
    DimensionAvailability,
    FilterDimension,
    SegmentFilterResult,
)


class SegmentFilterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filters: dict[FilterDimension, StrictStr] = Field(min_length=1)

    @field_validator("filters")
    @classmethod
    def _values_must_contain_nonblank_text(
        cls, value: dict[FilterDimension, str]
    ) -> dict[FilterDimension, str]:
        if any(not item.strip() for item in value.values()):
            raise ValueError("filter values must be non-empty text")
        return value


class CompetitionSegmentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    series_id: str
    title: str
    competition_id: str | None
    competition_name: str | None
    tournament_id: str | None
    tournament_name: str | None
    stage: str | None
    game_id: str | None
    session: str | None
    session_valid: bool | None
    finished: bool | None
    team_id: str | None
    team_name: str | None
    player_id: str | None
    player_name: str | None
    map_name: str | None
    agent_id: str | None
    agent_name: str | None
    patch: str | None
    side: str | None

    @classmethod
    def from_segment(cls, segment: CompetitionSegment) -> "CompetitionSegmentResponse":
        return cls.model_validate(asdict(segment))


class DimensionAvailabilityResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimension: FilterDimension
    state: AvailabilityState
    records_with_value: int
    records_without_value: int
    reason: str | None

    @classmethod
    def from_status(cls, status: DimensionAvailability) -> "DimensionAvailabilityResponse":
        return cls.model_validate(asdict(status))


class SegmentFilterResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    segments: tuple[CompetitionSegmentResponse, ...]
    requested_dimensions: tuple[FilterDimension, ...]
    applied_dimensions: tuple[FilterDimension, ...]
    dimension_availability: tuple[DimensionAvailabilityResponse, ...]
    complete: bool

    @classmethod
    def from_result(cls, result: SegmentFilterResult) -> "SegmentFilterResponse":
        segments = result.segments if result.applied_dimensions else ()
        return cls(
            segments=tuple(CompetitionSegmentResponse.from_segment(item) for item in segments),
            requested_dimensions=result.requested_dimensions,
            applied_dimensions=result.applied_dimensions,
            dimension_availability=tuple(
                DimensionAvailabilityResponse.from_status(status)
                for status in result.dimension_availability
            ),
            complete=result.complete,
        )
