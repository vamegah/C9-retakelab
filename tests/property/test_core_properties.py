"""Property-based invariants and 100x determinism checks for src/core (NFR-9, NFR-15)."""

from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from src.core.audit import GENESIS_HASH, chain_entry, verify_chain
from src.core.datasets import (
    compute_dataset_sha256,
    parse_buy_records,
    parse_dataset_document,
    parse_rounds,
)
from src.core.errors import DataIntegrityError
from src.core.hashing import canonical_json, canonical_sha256
from src.core.records import BuyRecord, RoundRecord
from tests.helpers import make_buy, make_document, make_round

DETERMINISM_RUNS = 100

json_scalars = (
    st.none()
    | st.booleans()
    | st.integers()
    | st.floats(allow_nan=False, allow_infinity=False)
    | st.text()
)
json_values = st.recursive(
    json_scalars,
    lambda children: (
        st.lists(children, max_size=4) | st.dictionaries(st.text(max_size=8), children, max_size=4)
    ),
    max_leaves=12,
)
finite = st.floats(min_value=0, max_value=200, allow_nan=False, allow_infinity=False)
coordinates = st.one_of(
    st.just((None, None)),
    st.tuples(
        st.floats(min_value=-1e6, max_value=1e6, allow_nan=False),
        st.floats(min_value=-1e6, max_value=1e6, allow_nan=False),
    ),
)


@st.composite
def round_rows(draw: st.DrawFn) -> dict[str, Any]:
    defenders = draw(st.integers(1, 5))
    plant_x, plant_y = draw(coordinates)
    return make_round(
        0,
        round_number=draw(st.integers(1, 30)),
        map=draw(st.sampled_from(["Ascent", "Bind", "Haven"])),
        site=draw(st.sampled_from(["A", "B", "C"])),
        spike_planted=draw(st.booleans()),
        plant_time_sec=draw(finite),
        round_time_sec=draw(finite),
        attackers_alive_at_plant=draw(st.integers(1, 5)),
        defenders_alive_at_plant=defenders,
        defuse_kits=draw(st.integers(0, defenders)),
        utility_remaining={
            "smoke": draw(st.integers(0, 2)),
            "flash": draw(st.integers(0, 4)),
            "recon": draw(st.integers(0, 2)),
            "molly": draw(st.integers(0, 2)),
        },
        ultimates_available=draw(st.integers(0, 5)),
        plant_cluster=draw(st.none() | st.integers(0, 3)),
        plant_x=plant_x,
        plant_y=plant_y,
        retake_won=draw(st.booleans()),
    )


def _reverse_keys(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _reverse_keys(value[key]) for key in reversed(list(value))}
    if isinstance(value, list):
        return [_reverse_keys(item) for item in value]
    return value


@given(json_values)
def test_canonical_hash_is_invariant_to_key_order(value: Any) -> None:
    assert canonical_json(_reverse_keys(value)) == canonical_json(value)
    assert canonical_sha256(_reverse_keys(value)) == canonical_sha256(value)


@given(round_rows())
def test_round_record_round_trips_through_its_json_form(row: dict[str, Any]) -> None:
    record = RoundRecord.model_validate(row)

    assert RoundRecord.model_validate(record.model_dump(mode="json")) == record


@given(round_rows(), st.text(min_size=1, max_size=12))
def test_any_unknown_field_is_rejected_with_its_name(row: dict[str, Any], extra: str) -> None:
    if extra in RoundRecord.model_fields:
        return
    with pytest.raises(DataIntegrityError) as caught:
        parse_rounds([{**row, extra: 1}])

    assert caught.value.row_index == 0
    assert caught.value.field == extra


@given(st.integers(2, 12), st.randoms(use_true_random=False))
def test_dataset_checksum_is_invariant_to_row_order(n: int, rng: Any) -> None:
    document = make_document(n)
    rounds = list(parse_rounds(document["rounds"]))
    buys = list(parse_buy_records(document["buy_records"]))
    rng.shuffle(rounds)
    rng.shuffle(buys)

    assert compute_dataset_sha256(rounds, buys) == document["header"]["sha256"]


@given(st.integers(1, 12), st.data())
def test_any_single_field_tamper_is_refused(n: int, data: st.DataObject) -> None:
    document = make_document(n)
    index = data.draw(st.integers(0, n - 1))
    document["rounds"][index]["retake_won"] = not document["rounds"][index]["retake_won"]

    with pytest.raises(DataIntegrityError) as caught:
        parse_dataset_document(document)

    assert caught.value.field == "sha256"


@given(st.lists(st.text(max_size=20), min_size=1, max_size=8))
def test_audit_chain_built_from_any_outcomes_verifies(outcomes: list[str]) -> None:
    entries = []
    prev_hash = GENESIS_HASH
    for outcome in outcomes:
        entry = chain_entry(
            prev_hash,
            ts="2026-12-23T10:00:00Z",
            actor="cli",
            action="dataset_ingest",
            target="dataset:unit-synthetic",
            dataset_id="unit-synthetic",
            model_sha256=None,
            outcome=outcome,
        )
        entries.append(entry)
        prev_hash = entry.hash

    verify_chain(entries)


def test_dataset_checksum_is_deterministic_over_100_runs() -> None:
    document = make_document(12)

    hashes = {
        compute_dataset_sha256(
            parse_rounds(document["rounds"]), parse_buy_records(document["buy_records"])
        )
        for _ in range(DETERMINISM_RUNS)
    }

    assert hashes == {document["header"]["sha256"]}


def test_document_parsing_is_deterministic_over_100_runs() -> None:
    document = make_document(12)

    hashes = {
        canonical_sha256(
            {
                "header": parsed.header.model_dump(mode="json"),
                "rounds": [record.model_dump(mode="json") for record in parsed.rounds],
                "buy_records": [record.model_dump(mode="json") for record in parsed.buy_records],
            }
        )
        for parsed in (parse_dataset_document(document) for _ in range(DETERMINISM_RUNS))
    }

    assert len(hashes) == 1


def test_canonical_hash_is_deterministic_over_100_runs() -> None:
    value = {"rounds": [make_round(i) for i in range(5)], "buy": make_buy(make_round(0))}

    assert len({canonical_sha256(value) for _ in range(DETERMINISM_RUNS)}) == 1


def test_audit_entry_hash_is_deterministic_over_100_runs() -> None:
    hashes = {
        chain_entry(
            GENESIS_HASH,
            ts="2026-12-23T10:00:00Z",
            actor="service",
            action="dataset_load",
            target="dataset:unit-synthetic",
            dataset_id="unit-synthetic",
            model_sha256=None,
            outcome="verified",
        ).hash
        for _ in range(DETERMINISM_RUNS)
    }

    assert len(hashes) == 1


def test_buy_record_round_trips_through_its_json_form() -> None:
    record = BuyRecord.model_validate(make_buy(make_round(3)))

    assert BuyRecord.model_validate(record.model_dump(mode="json")) == record
