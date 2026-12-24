from typing import Any

import pytest
from pydantic import ValidationError as PydanticValidationError

from src.core.records import (
    SCHEMA_VERSION,
    BuyRecord,
    DatasetHeader,
    RoundRecord,
    SeriesRef,
    UtilityCounts,
)
from tests.helpers import CREATED_AT, SOURCE, make_buy, make_round


def _header(**overrides: Any) -> dict[str, Any]:
    header: dict[str, Any] = {
        "dataset_id": "unit-synthetic",
        "schema_version": SCHEMA_VERSION,
        "sha256": "a" * 64,
        "row_count": 1,
        "synthetic": True,
        "created_at": CREATED_AT,
        "source": SOURCE,
    }
    header.update(overrides)
    return header


def _error_fields(exc: PydanticValidationError) -> list[str]:
    return [".".join(str(part) for part in error["loc"]) for error in exc.errors()]


def test_round_record_accepts_a_valid_row() -> None:
    record = RoundRecord.model_validate(make_round(1))

    assert record.round_id == "T-S01-R02"
    assert record.utility_remaining == UtilityCounts(smoke=1, flash=1, recon=0, molly=2)
    assert (record.plant_x, record.plant_y, record.plant_cluster) == (0.25, 0.75, None)


def test_round_record_accepts_whole_number_seconds_as_floats() -> None:
    record = RoundRecord.model_validate(make_round(1, plant_time_sec=30, round_time_sec=75))

    assert (record.plant_time_sec, record.round_time_sec) == (30.0, 75.0)
    assert record.model_dump(mode="json")["plant_time_sec"] == 30.0


def test_round_record_dump_round_trips() -> None:
    record = RoundRecord.model_validate(make_round(2))

    assert RoundRecord.model_validate(record.model_dump(mode="json")) == record


def test_round_record_is_immutable() -> None:
    record = RoundRecord.model_validate(make_round(1))

    with pytest.raises(PydanticValidationError):
        record.retake_won = not record.retake_won  # type: ignore[misc]


def test_round_record_forbids_unknown_fields() -> None:
    with pytest.raises(PydanticValidationError) as caught:
        RoundRecord.model_validate(make_round(1, player_rating=1.3))

    assert _error_fields(caught.value) == ["player_rating"]
    assert caught.value.errors()[0]["type"] == "extra_forbidden"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("round_id", ""),
        ("round_id", "../etc/passwd"),
        ("series_id", "has space"),
        ("opponent_id", "x" * 65),
        ("round_number", 0),
        ("map", ""),
        ("site", "D"),
        ("spike_planted", 1),
        ("plant_time_sec", -0.1),
        ("plant_time_sec", "40.5"),
        ("round_time_sec", float("nan")),
        ("attackers_alive_at_plant", 0),
        ("attackers_alive_at_plant", 6),
        ("defenders_alive_at_plant", 6),
        ("defenders_alive_at_plant", 2.0),
        ("defuse_kits", -1),
        ("defuse_kits", 4),
        ("ultimates_available", -1),
        ("ultimates_available", True),
        ("plant_cluster", -1),
        ("plant_x", float("inf")),
        ("retake_won", "true"),
        ("synthetic", 0),
    ],
)
def test_round_record_rejects_out_of_contract_values(field: str, value: object) -> None:
    with pytest.raises(PydanticValidationError) as caught:
        RoundRecord.model_validate(make_round(1, **{field: value}))

    assert field in _error_fields(caught.value)


def test_defuse_kits_may_equal_but_not_exceed_defenders_alive() -> None:
    assert RoundRecord.model_validate(make_round(1, defuse_kits=3)).defuse_kits == 3

    with pytest.raises(PydanticValidationError) as caught:
        RoundRecord.model_validate(make_round(1, defenders_alive_at_plant=2, defuse_kits=3))

    assert _error_fields(caught.value) == ["defuse_kits"]
    assert "defenders_alive_at_plant" in caught.value.errors()[0]["msg"]


@pytest.mark.parametrize(("plant_x", "plant_y"), [(0.4, None), (None, 0.4)])
def test_plant_coordinates_must_be_paired(plant_x: float | None, plant_y: float | None) -> None:
    with pytest.raises(PydanticValidationError) as caught:
        RoundRecord.model_validate(make_round(1, plant_x=plant_x, plant_y=plant_y))

    assert _error_fields(caught.value) == ["plant_y"]


@pytest.mark.parametrize(
    "field", ["plant_cluster", "plant_x", "plant_y", "synthetic", "retake_won"]
)
def test_round_record_requires_every_field_even_when_nullable(field: str) -> None:
    row = make_round(1)
    del row[field]

    with pytest.raises(PydanticValidationError) as caught:
        RoundRecord.model_validate(row)

    assert caught.value.errors()[0]["type"] == "missing"
    assert field in _error_fields(caught.value)


@pytest.mark.parametrize(
    ("name", "maximum"), [("smoke", 2), ("flash", 4), ("recon", 2), ("molly", 2)]
)
def test_utility_counts_enforce_the_v1_ranges(name: str, maximum: int) -> None:
    counts = {"smoke": 0, "flash": 0, "recon": 0, "molly": 0}

    assert getattr(UtilityCounts.model_validate({**counts, name: maximum}), name) == maximum
    for bad in (-1, maximum + 1):
        with pytest.raises(PydanticValidationError):
            UtilityCounts.model_validate({**counts, name: bad})


def test_utility_counts_require_all_four_types_and_no_others() -> None:
    with pytest.raises(PydanticValidationError):
        UtilityCounts.model_validate({"smoke": 1, "flash": 1, "recon": 1})
    with pytest.raises(PydanticValidationError):
        UtilityCounts.model_validate({"smoke": 1, "flash": 1, "recon": 1, "molly": 1, "wall": 1})


def test_round_record_reports_nested_utility_field() -> None:
    row = make_round(1)
    row["utility_remaining"]["flash"] = 5

    with pytest.raises(PydanticValidationError) as caught:
        RoundRecord.model_validate(row)

    assert _error_fields(caught.value) == ["utility_remaining.flash"]


def test_buy_record_accepts_valid_row_and_rejects_bad_values() -> None:
    row = make_buy(make_round(1))

    assert BuyRecord.model_validate(row).credits_remaining == 900
    for field, value in (("credits_spent", -50), ("credits_remaining", 1.5), ("round_id", "a/b")):
        with pytest.raises(PydanticValidationError) as caught:
            BuyRecord.model_validate({**row, field: value})
        assert _error_fields(caught.value) == [field]
    with pytest.raises(PydanticValidationError):
        BuyRecord.model_validate({**row, "weapon": "rifle"})


def test_dataset_header_accepts_the_nfr6_block() -> None:
    header = DatasetHeader.model_validate(_header())

    assert set(DatasetHeader.model_fields) == {
        "dataset_id",
        "schema_version",
        "sha256",
        "row_count",
        "synthetic",
        "created_at",
        "source",
    }
    assert header.created_at == CREATED_AT


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("dataset_id", "../registry"),
        ("schema_version", "1.0"),
        ("sha256", "A" * 64),
        ("sha256", "a" * 63),
        ("row_count", -1),
        ("synthetic", "yes"),
        ("created_at", "2026-12-23 00:00:00"),
        ("created_at", "2026-13-01T00:00:00Z"),
        ("created_at", "2026-12-23T00:00:00+00:00"),
        ("created_at", 1798000000),
        ("source", ""),
    ],
)
def test_dataset_header_rejects_malformed_values(field: str, value: object) -> None:
    with pytest.raises(PydanticValidationError) as caught:
        DatasetHeader.model_validate(_header(**{field: value}))

    assert _error_fields(caught.value) == [field]


def test_dataset_header_forbids_unknown_fields() -> None:
    with pytest.raises(PydanticValidationError):
        DatasetHeader.model_validate(_header(n=400))


def test_series_ref_holds_a_validated_series_id() -> None:
    assert SeriesRef(series_id="T-S01").series_id == "T-S01"
    with pytest.raises(PydanticValidationError):
        SeriesRef(series_id="")
