"""Normalized internal record schema (FR-2, NFR-6).

Field names and ranges follow the v1 data contract. The fields ``series_id``,
``round_number``, ``opponent_id``, ``plant_x`` and ``plant_y`` and the
``BuyRecord`` shape are the approved v2 extension recorded in ADR-0003.
No GRID field name appears here.
"""

from datetime import datetime
from typing import Annotated, Final, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
)

SCHEMA_VERSION: Final = "1.0.0"

_TIMESTAMP_FORMAT: Final = "%Y-%m-%dT%H:%M:%SZ"


def _require_utc_timestamp(value: str) -> str:
    try:
        datetime.strptime(value, _TIMESTAMP_FORMAT)
    except ValueError as exc:
        raise ValueError("must be a UTC timestamp formatted as YYYY-MM-DDTHH:MM:SSZ") from exc
    return value


Identifier = Annotated[
    str,
    StringConstraints(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$"),
]
Label = Annotated[str, StringConstraints(min_length=1, max_length=64)]
Sha256Hex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
SemVer = Annotated[str, StringConstraints(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")]
UtcTimestamp = Annotated[
    str,
    StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$"),
    AfterValidator(_require_utc_timestamp),
]


class Record(BaseModel):
    """Base for every record: unknown fields and type coercion are rejected."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, allow_inf_nan=False)


class UtilityCounts(Record):
    """Per-type utility counts with the v1 inventory ranges."""

    smoke: int = Field(ge=0, le=2)
    flash: int = Field(ge=0, le=4)
    recon: int = Field(ge=0, le=2)
    molly: int = Field(ge=0, le=2)


class RoundRecord(Record):
    round_id: Identifier
    series_id: Identifier
    round_number: int = Field(ge=1)
    opponent_id: Identifier
    map: Label
    site: Literal["A", "B", "C"]
    spike_planted: bool
    plant_time_sec: float = Field(ge=0)
    round_time_sec: float = Field(ge=0)
    attackers_alive_at_plant: int = Field(ge=1, le=5)
    defenders_alive_at_plant: int = Field(ge=1, le=5)
    defuse_kits: int = Field(ge=0)
    utility_remaining: UtilityCounts
    ultimates_available: int = Field(ge=0)
    plant_cluster: int | None = Field(ge=0)
    plant_x: float | None
    plant_y: float | None
    retake_won: bool
    synthetic: bool

    @field_validator("defuse_kits")
    @classmethod
    def _defuse_kits_within_defenders(cls, value: int, info: ValidationInfo) -> int:
        defenders = info.data.get("defenders_alive_at_plant")
        if isinstance(defenders, int) and value > defenders:
            raise ValueError("must not exceed defenders_alive_at_plant")
        return value

    @field_validator("plant_y")
    @classmethod
    def _coordinates_are_paired(cls, value: float | None, info: ValidationInfo) -> float | None:
        if "plant_x" in info.data and (info.data["plant_x"] is None) != (value is None):
            raise ValueError("plant_x and plant_y must both be present or both be null")
        return value


class BuyRecord(Record):
    round_id: Identifier
    credits_spent: int = Field(ge=0)
    credits_remaining: int = Field(ge=0)
    utility_bought: UtilityCounts


class DatasetHeader(Record):
    """NFR-6 header block, plus the v1 ``source`` description."""

    dataset_id: Identifier
    schema_version: SemVer
    sha256: Sha256Hex
    row_count: int = Field(ge=0)
    synthetic: bool
    created_at: UtcTimestamp
    source: Annotated[str, StringConstraints(min_length=1, max_length=500)]


class SeriesRef(Record):
    series_id: Identifier
