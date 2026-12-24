import copy
from typing import Any

import pytest

from src.core.datasets import (
    Dataset,
    check_relations,
    compute_dataset_sha256,
    parse_buy_records,
    parse_dataset_document,
    parse_header,
    parse_rounds,
    verify_dataset,
    verify_registration,
)
from src.core.errors import DataIntegrityError
from src.core.records import SCHEMA_VERSION
from tests.helpers import make_buy, make_document, make_round


def _dataset(document: dict[str, Any]) -> Dataset:
    return Dataset(
        header=parse_header(document["header"]),
        rounds=parse_rounds(document["rounds"]),
        buy_records=parse_buy_records(document["buy_records"]),
    )


def test_parse_dataset_document_returns_verified_records() -> None:
    document = make_document(6)

    dataset = parse_dataset_document(document)

    assert dataset.header.dataset_id == "unit-synthetic"
    assert dataset.header.row_count == len(dataset.rounds) == 6
    assert len(dataset.buy_records) == 6
    assert dataset.header.sha256 == compute_dataset_sha256(dataset.rounds, dataset.buy_records)


def test_invalid_row_raises_data_integrity_error_with_row_index_and_field() -> None:
    document = make_document(6)
    document["rounds"][4]["attackers_alive_at_plant"] = 9

    with pytest.raises(DataIntegrityError) as caught:
        parse_dataset_document(document)

    assert caught.value.code == "C9-DATA-001"
    assert (caught.value.row_index, caught.value.field) == (4, "attackers_alive_at_plant")
    assert str(caught.value).startswith("rounds[4].attackers_alive_at_plant: ")


def test_unknown_row_field_is_rejected_not_silently_skipped() -> None:
    rows = [make_round(0), make_round(1, kills=3)]

    with pytest.raises(DataIntegrityError) as caught:
        parse_rounds(rows)

    assert (caught.value.row_index, caught.value.field) == (1, "kills")


def test_nested_field_and_additional_error_count_are_reported() -> None:
    row = make_round(0, site="Z")
    row["utility_remaining"]["molly"] = 7

    with pytest.raises(DataIntegrityError) as caught:
        parse_rounds([row])

    assert caught.value.field == "site"
    assert "+1 more error(s) in this row" in str(caught.value)

    row = make_round(0)
    row["utility_remaining"]["molly"] = 7
    with pytest.raises(DataIntegrityError) as caught:
        parse_rounds([row])
    assert caught.value.field == "utility_remaining.molly"


def test_error_message_does_not_echo_the_rejected_value() -> None:
    with pytest.raises(DataIntegrityError) as caught:
        parse_rounds([make_round(0, map=["leaked-value"])])

    assert "leaked-value" not in str(caught.value)


def test_invalid_buy_record_reports_its_own_section_and_index() -> None:
    rounds = [make_round(0), make_round(1)]
    buys = [make_buy(rounds[0]), make_buy(rounds[1], credits_spent=-1)]

    with pytest.raises(DataIntegrityError) as caught:
        parse_buy_records(buys)

    assert (caught.value.row_index, caught.value.field) == (1, "credits_spent")
    assert str(caught.value).startswith("buy_records[1].credits_spent: ")


@pytest.mark.parametrize("bad_row", [None, 7, "row", [1, 2]])
def test_row_that_is_not_an_object_is_rejected_with_its_index(bad_row: object) -> None:
    with pytest.raises(DataIntegrityError) as caught:
        parse_rounds([make_round(0), bad_row])

    assert (caught.value.row_index, caught.value.field) == (1, "rounds")


@pytest.mark.parametrize("bad_section", [None, {"0": {}}, "rows", 3])
def test_section_that_is_not_a_list_is_rejected(bad_section: object) -> None:
    with pytest.raises(DataIntegrityError) as caught:
        parse_rounds(bad_section)

    assert (caught.value.row_index, caught.value.field) == (None, "rounds")


@pytest.mark.parametrize("bad_document", [None, [], "text", 5])
def test_document_that_is_not_an_object_is_rejected(bad_document: object) -> None:
    with pytest.raises(DataIntegrityError, match="expected an object"):
        parse_dataset_document(bad_document)


@pytest.mark.parametrize("section", ["header", "rounds", "buy_records"])
def test_document_missing_a_section_is_rejected(section: str) -> None:
    document = make_document(2)
    del document[section]

    with pytest.raises(DataIntegrityError) as caught:
        parse_dataset_document(document)

    assert caught.value.field == section


def test_document_with_an_unknown_section_is_rejected() -> None:
    document = make_document(2)
    document["notes"] = []

    with pytest.raises(DataIntegrityError) as caught:
        parse_dataset_document(document)

    assert caught.value.field == "notes"


def test_header_errors_name_the_header_field() -> None:
    document = make_document(2)
    document["header"]["sha256"] = "not-a-hash"

    with pytest.raises(DataIntegrityError) as caught:
        parse_dataset_document(document)

    assert (caught.value.row_index, caught.value.field) == (None, "sha256")
    assert str(caught.value).startswith("header.sha256: ")

    with pytest.raises(DataIntegrityError) as caught:
        parse_header(["not", "an", "object"])
    assert caught.value.field == "header"


def test_checksum_is_independent_of_row_order() -> None:
    dataset = _dataset(make_document(6))

    assert compute_dataset_sha256(
        tuple(reversed(dataset.rounds)), tuple(reversed(dataset.buy_records))
    ) == compute_dataset_sha256(dataset.rounds, dataset.buy_records)


def test_checksum_changes_when_any_record_value_changes() -> None:
    document = make_document(6)
    original = _dataset(document)
    changed = copy.deepcopy(document)
    changed["rounds"][3]["retake_won"] = not changed["rounds"][3]["retake_won"]
    changed_buy = copy.deepcopy(document)
    changed_buy["buy_records"][0]["credits_remaining"] += 50

    baseline = compute_dataset_sha256(original.rounds, original.buy_records)

    assert compute_dataset_sha256(parse_rounds(changed["rounds"]), original.buy_records) != baseline
    assert (
        compute_dataset_sha256(original.rounds, parse_buy_records(changed_buy["buy_records"]))
        != baseline
    )


def test_tampered_record_fails_checksum_verification() -> None:
    document = make_document(6)
    document["rounds"][2]["retake_won"] = not document["rounds"][2]["retake_won"]

    with pytest.raises(DataIntegrityError) as caught:
        parse_dataset_document(document)

    assert caught.value.code == "C9-DATA-001"
    assert caught.value.field == "sha256"
    assert "sha256 mismatch" in str(caught.value)


def test_removed_row_fails_row_count_verification() -> None:
    document = make_document(6)
    removed = document["rounds"].pop()
    document["buy_records"] = [
        row for row in document["buy_records"] if row["round_id"] != removed["round_id"]
    ]

    with pytest.raises(DataIntegrityError) as caught:
        parse_dataset_document(document)

    assert caught.value.field == "row_count"


def test_schema_version_mismatch_is_refused() -> None:
    document = make_document(3)
    document["header"]["schema_version"] = "2.0.0"

    with pytest.raises(DataIntegrityError) as caught:
        parse_dataset_document(document)

    assert caught.value.field == "schema_version"
    assert SCHEMA_VERSION in str(caught.value)

    with pytest.raises(DataIntegrityError):
        verify_dataset(_dataset(make_document(3)), expected_schema_version="9.9.9")


def test_row_synthetic_flag_must_match_the_header() -> None:
    rounds = [make_round(0), make_round(1, synthetic=False)]
    document = make_document(rounds=rounds)

    with pytest.raises(DataIntegrityError) as caught:
        parse_dataset_document(document)

    assert (caught.value.row_index, caught.value.field) == (1, "synthetic")


def test_duplicate_round_id_is_rejected() -> None:
    rounds = parse_rounds([make_round(0), make_round(1, round_id=make_round(0)["round_id"])])

    with pytest.raises(DataIntegrityError) as caught:
        check_relations(rounds, ())

    assert (caught.value.row_index, caught.value.field) == (1, "round_id")


def test_duplicate_round_number_within_a_series_is_rejected() -> None:
    rounds = parse_rounds([make_round(0), make_round(1, round_number=1)])

    with pytest.raises(DataIntegrityError) as caught:
        check_relations(rounds, ())

    assert (caught.value.row_index, caught.value.field) == (1, "round_number")


def test_buy_record_must_reference_an_existing_round_exactly_once() -> None:
    round_rows = [make_round(0), make_round(1)]
    rounds = parse_rounds(round_rows)

    with pytest.raises(DataIntegrityError, match="no round with round_id") as caught:
        check_relations(rounds, parse_buy_records([make_buy(round_rows[0], round_id="T-S09-R01")]))
    assert (caught.value.row_index, caught.value.field) == (0, "round_id")

    duplicated = parse_buy_records([make_buy(round_rows[0]), make_buy(round_rows[0])])
    with pytest.raises(DataIntegrityError, match="duplicate round_id") as caught:
        check_relations(rounds, duplicated)
    assert (caught.value.row_index, caught.value.field) == (1, "round_id")


def test_rounds_without_buy_records_are_allowed() -> None:
    document = make_document(rounds=[make_round(0), make_round(1)], buy_records=[])

    assert parse_dataset_document(document).buy_records == ()


def test_verify_registration_accepts_the_registered_dataset() -> None:
    dataset = _dataset(make_document(4))

    verify_registration(dataset, dataset.header)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("sha256", "b" * 64),
        ("row_count", 5),
        ("created_at", "2027-01-01T00:00:00Z"),
        ("synthetic", False),
        ("schema_version", "1.0.1"),
        ("source", "another source"),
    ],
)
def test_verify_registration_rejects_any_header_difference(field: str, value: object) -> None:
    dataset = _dataset(make_document(4))
    entry = dataset.header.model_copy(update={field: value})

    with pytest.raises(DataIntegrityError) as caught:
        verify_registration(dataset, entry)

    assert caught.value.field == field
