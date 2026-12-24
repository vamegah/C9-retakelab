"""Fixture and GRID adapters behind the v1 data contract (v1 FR-1, v2 FR-1, FR-2)."""

import ast
import socket
from pathlib import Path
from typing import Any

import pytest

from src.adapter import grid as grid_module
from src.adapter.fixture import FixtureAdapter, read_fixture
from src.adapter.grid import GridAdapter
from src.adapter.registry import DatasetRegistry
from src.core.errors import ConfigError, DataIntegrityError, NotConfigured, NotFoundError
from src.core.records import BuyRecord, RoundRecord, SeriesRef
from tests.helpers import make_document, write_document

CONTRACT_METHODS = {"list_series", "get_rounds", "get_economy"}


def _public_methods(adapter_type: type) -> set[str]:
    return {name for name in vars(adapter_type) if not name.startswith("_")}


def _registered_fixture(tmp_path: Path, n: int = 10) -> tuple[Path, DatasetRegistry]:
    path = write_document(tmp_path / "fixtures" / "rounds.json", make_document(n))
    registry = DatasetRegistry(tmp_path / "registry.json")
    registry.register(read_fixture(path).header)
    return path, registry


def test_both_adapters_expose_exactly_the_three_contract_methods() -> None:
    assert _public_methods(FixtureAdapter) == CONTRACT_METHODS
    assert _public_methods(GridAdapter) == CONTRACT_METHODS


def test_read_fixture_returns_the_verified_dataset(tmp_path: Path) -> None:
    path = write_document(tmp_path / "rounds.json", make_document(5))

    dataset = read_fixture(path)

    assert dataset.header.synthetic is True
    assert dataset.header.row_count == len(dataset.rounds) == 5


def test_read_fixture_result_does_not_depend_on_line_endings(tmp_path: Path) -> None:
    lf = write_document(tmp_path / "lf.json", make_document(5))
    crlf = tmp_path / "crlf.json"
    crlf.write_bytes(lf.read_bytes().replace(b"\n", b"\r\n"))

    assert read_fixture(crlf) == read_fixture(lf)


def test_read_fixture_refuses_a_tampered_file(tmp_path: Path) -> None:
    document = make_document(5)
    document["rounds"][1]["attackers_alive_at_plant"] = 5
    path = write_document(tmp_path / "rounds.json", document)

    with pytest.raises(DataIntegrityError, match="sha256 mismatch") as caught:
        read_fixture(path)

    assert caught.value.code == "C9-DATA-001"


def test_read_fixture_reports_the_row_index_and_field_of_an_invalid_row(tmp_path: Path) -> None:
    document = make_document(5)
    document["rounds"][3]["site"] = "Z"
    path = write_document(tmp_path / "rounds.json", document)

    with pytest.raises(DataIntegrityError) as caught:
        read_fixture(path)

    assert (caught.value.row_index, caught.value.field) == (3, "site")


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (b"{broken", "not valid JSON"),
        (b"\xff\xfe\x00", "not valid UTF-8"),
        (b'{"header": {}, "header": {}, "rounds": [], "buy_records": []}', "duplicate JSON key"),
        (b"[]", "expected an object"),
    ],
)
def test_read_fixture_refuses_unreadable_content(
    tmp_path: Path, content: bytes, expected: str
) -> None:
    path = tmp_path / "rounds.json"
    path.write_bytes(content)

    with pytest.raises(DataIntegrityError, match=expected):
        read_fixture(path)


def test_read_fixture_reports_a_missing_file_as_not_found(tmp_path: Path) -> None:
    with pytest.raises(NotFoundError, match="does not exist") as caught:
        read_fixture(tmp_path / "absent.json")

    assert "C9_FIXTURE_PATH" in caught.value.remediation


def test_fixture_adapter_lists_series_in_order(tmp_path: Path) -> None:
    path, registry = _registered_fixture(tmp_path)

    series = FixtureAdapter(path, registry).list_series(league="any", season="any")

    assert series == [SeriesRef(series_id=f"T-S0{number}") for number in (1, 2, 3)]


def test_fixture_adapter_returns_rounds_of_one_series_by_round_number(tmp_path: Path) -> None:
    path, registry = _registered_fixture(tmp_path)

    rounds = FixtureAdapter(path, registry).get_rounds("T-S02")

    assert all(isinstance(record, RoundRecord) for record in rounds)
    assert [record.round_number for record in rounds] == [1, 2, 3, 4]
    assert {record.series_id for record in rounds} == {"T-S02"}
    assert all(record.synthetic for record in rounds)


def test_fixture_adapter_returns_economy_aligned_with_the_rounds(tmp_path: Path) -> None:
    path, registry = _registered_fixture(tmp_path)
    adapter = FixtureAdapter(path, registry)

    economy = adapter.get_economy("T-S03")

    assert all(isinstance(record, BuyRecord) for record in economy)
    assert [buy.round_id for buy in economy] == [r.round_id for r in adapter.get_rounds("T-S03")]


def test_fixture_adapter_reports_an_unknown_series(tmp_path: Path) -> None:
    path, registry = _registered_fixture(tmp_path)
    adapter = FixtureAdapter(path, registry)

    for call in (adapter.get_rounds, adapter.get_economy):
        with pytest.raises(NotFoundError, match="'T-S99' is not in the fixture dataset"):
            call("T-S99")


def test_fixture_adapter_refuses_a_fixture_that_is_not_registered(tmp_path: Path) -> None:
    path = write_document(tmp_path / "rounds.json", make_document(6))
    adapter = FixtureAdapter(path, DatasetRegistry(tmp_path / "registry.json"))

    with pytest.raises(NotFoundError, match="not in the registry"):
        adapter.list_series("any", "any")


def test_fixture_adapter_refuses_a_fixture_replaced_after_registration(tmp_path: Path) -> None:
    path, registry = _registered_fixture(tmp_path, n=10)
    write_document(path, make_document(11))
    adapter = FixtureAdapter(path, registry)

    for call, argument in (
        (adapter.get_rounds, "T-S01"),
        (adapter.get_economy, "T-S01"),
    ):
        with pytest.raises(DataIntegrityError, match="does not match the registry value"):
            call(argument)
    with pytest.raises(DataIntegrityError):
        adapter.list_series("any", "any")


@pytest.mark.parametrize("api_key", [None, "", "configured-key"])
def test_grid_adapter_raises_not_configured_from_every_method(api_key: str | None) -> None:
    adapter = GridAdapter(api_key=api_key)
    calls: list[tuple[Any, tuple[str, ...]]] = [
        (adapter.list_series, ("league", "season")),
        (adapter.get_rounds, ("series",)),
        (adapter.get_economy, ("series",)),
    ]

    for method, arguments in calls:
        with pytest.raises(NotConfigured) as caught:
            method(*arguments)
        assert isinstance(caught.value, ConfigError)
        assert caught.value.code == "C9-CONFIG-005"
        assert "fixture" in caught.value.remediation
        if api_key:
            assert "has not been verified" in str(caught.value)
            assert api_key not in str(caught.value)
        else:
            assert "C9_GRID_API_KEY is not set" in str(caught.value)


def test_grid_adapter_never_opens_a_network_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("the GRID stub must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)

    for api_key in (None, "configured-key"):
        adapter = GridAdapter(api_key=api_key)
        with pytest.raises(NotConfigured):
            adapter.list_series("league", "season")
        with pytest.raises(NotConfigured):
            adapter.get_rounds("series")
        with pytest.raises(NotConfigured):
            adapter.get_economy("series")


def test_grid_module_contains_no_network_or_url_code() -> None:
    source = Path(grid_module.__file__).read_text(encoding="utf-8")
    imported: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])

    assert imported == {"typing", "src"}
    assert "http://" not in source and "https://" not in source
