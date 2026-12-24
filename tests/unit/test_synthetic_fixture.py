"""Deterministic, explicitly synthetic fixture generation (NFR-6, NFR-9)."""

from scripts.generate_synthetic_fixture import (
    DEFAULT_OUTPUT,
    DEFAULT_PARAMETERS,
    build_document,
    load_generator_parameters,
    render,
)
from src.adapter.fixture import read_fixture


def test_synthetic_fixture_is_deterministic_valid_and_matches_its_design_parameters() -> None:
    parameters = load_generator_parameters(DEFAULT_PARAMETERS)

    first = render(build_document(parameters))
    second = render(build_document(parameters))
    committed = DEFAULT_OUTPUT.read_text(encoding="utf-8").replace("\r\n", "\n")
    dataset = read_fixture(DEFAULT_OUTPUT)

    assert first == second == committed
    assert dataset.header.dataset_id == parameters["dataset_id"]
    assert dataset.header.row_count == len(dataset.rounds) == 1200
    assert dataset.header.synthetic is True
    assert "SYNTHETIC" in dataset.header.source
    assert len(dataset.buy_records) == dataset.header.row_count
    assert all(record.synthetic for record in dataset.rounds)
