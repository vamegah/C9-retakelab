"""SQLite dataset store and the verified load path (FR-1, FR-4, NFR-6, NFR-10)."""

import sqlite3
from pathlib import Path

import pytest

from src.adapter.database import transaction
from src.adapter.loader import load_verified_dataset
from src.adapter.registry import DatasetRegistry
from src.adapter.store import DatasetStore
from src.core.datasets import Dataset, compute_dataset_sha256, parse_dataset_document
from src.core.errors import DataIntegrityError, NotFoundError
from tests.helpers import make_document, make_round


def _dataset(n: int = 6, dataset_id: str = "unit-synthetic") -> Dataset:
    return parse_dataset_document(make_document(n, dataset_id=dataset_id))


def _stored(connection: sqlite3.Connection, tmp_path: Path, dataset: Dataset) -> DatasetRegistry:
    """Store ``dataset`` and register it, as a completed ingest would."""
    with transaction(connection):
        DatasetStore(connection).insert_dataset(dataset)
    registry = DatasetRegistry(tmp_path / "registry.json")
    registry.register(dataset.header)
    return registry


def test_stored_dataset_reads_back_identical(connection: sqlite3.Connection) -> None:
    dataset = _dataset(9)
    store = DatasetStore(connection)
    with transaction(connection):
        store.insert_dataset(dataset)

    loaded = store.load_dataset("unit-synthetic")

    assert loaded.header == dataset.header
    assert loaded.rounds == tuple(sorted(dataset.rounds, key=lambda record: record.round_id))
    assert loaded.buy_records == tuple(
        sorted(dataset.buy_records, key=lambda record: record.round_id)
    )
    assert compute_dataset_sha256(loaded.rounds, loaded.buy_records) == dataset.header.sha256


def test_null_coordinates_and_cluster_survive_the_round_trip(
    connection: sqlite3.Connection,
) -> None:
    rows = [make_round(0), make_round(1)]
    dataset = parse_dataset_document(make_document(rounds=rows))
    with transaction(connection):
        DatasetStore(connection).insert_dataset(dataset)

    loaded = {r.round_id: r for r in DatasetStore(connection).load_dataset("unit-synthetic").rounds}

    assert (loaded["T-S01-R01"].plant_x, loaded["T-S01-R01"].plant_y) == (None, None)
    assert (loaded["T-S01-R02"].plant_x, loaded["T-S01-R02"].plant_y) == (0.25, 0.75)
    assert loaded["T-S01-R01"].plant_cluster is None


def test_two_datasets_are_stored_side_by_side(connection: sqlite3.Connection) -> None:
    store = DatasetStore(connection)
    with transaction(connection):
        store.insert_dataset(_dataset(4, "first"))
        store.insert_dataset(_dataset(7, "second"))

    assert len(store.load_dataset("first").rounds) == 4
    assert len(store.load_dataset("second").rounds) == 7
    assert store.find_header("third") is None


def test_inserting_the_same_dataset_twice_is_rejected(connection: sqlite3.Connection) -> None:
    store = DatasetStore(connection)
    with transaction(connection):
        store.insert_dataset(_dataset())

    with pytest.raises(sqlite3.IntegrityError), transaction(connection):
        store.insert_dataset(_dataset())

    assert connection.execute("SELECT COUNT(*) FROM rounds").fetchone() == (6,)


def test_loading_an_unknown_dataset_is_a_not_found_error(connection: sqlite3.Connection) -> None:
    with pytest.raises(NotFoundError, match="'missing' is not in the database") as caught:
        DatasetStore(connection).load_dataset("missing")

    assert caught.value.code == "C9-NOTFOUND-006"


def test_verified_load_returns_the_dataset(connection: sqlite3.Connection, tmp_path: Path) -> None:
    dataset = _dataset()
    registry = _stored(connection, tmp_path, dataset)

    loaded = load_verified_dataset(registry, DatasetStore(connection), "unit-synthetic")

    assert loaded.header == dataset.header
    assert len(loaded.rounds) == 6


def test_verified_load_refuses_a_row_changed_in_the_database(
    connection: sqlite3.Connection, tmp_path: Path
) -> None:
    registry = _stored(connection, tmp_path, _dataset())
    connection.execute(
        "UPDATE rounds SET retake_won = 1 - retake_won WHERE round_id = ?", ("T-S01-R03",)
    )

    with pytest.raises(DataIntegrityError, match="sha256 mismatch") as caught:
        load_verified_dataset(registry, DatasetStore(connection), "unit-synthetic")

    assert caught.value.code == "C9-DATA-001"
    assert caught.value.field == "sha256"


def test_verified_load_refuses_a_changed_buy_record(
    connection: sqlite3.Connection, tmp_path: Path
) -> None:
    registry = _stored(connection, tmp_path, _dataset())
    connection.execute("UPDATE buy_records SET credits_spent = credits_spent + 50")

    with pytest.raises(DataIntegrityError) as caught:
        load_verified_dataset(registry, DatasetStore(connection), "unit-synthetic")

    assert caught.value.field == "sha256"


def test_verified_load_refuses_a_deleted_row(
    connection: sqlite3.Connection, tmp_path: Path
) -> None:
    registry = _stored(connection, tmp_path, _dataset())
    connection.execute("DELETE FROM buy_records WHERE round_id = ?", ("T-S02-R02",))
    connection.execute("DELETE FROM rounds WHERE round_id = ?", ("T-S02-R02",))

    with pytest.raises(DataIntegrityError) as caught:
        load_verified_dataset(registry, DatasetStore(connection), "unit-synthetic")

    assert caught.value.field == "row_count"


def test_verified_load_refuses_a_header_that_differs_from_the_registry(
    connection: sqlite3.Connection, tmp_path: Path
) -> None:
    registry = _stored(connection, tmp_path, _dataset())
    connection.execute("UPDATE dataset_registry SET schema_version = ?", ("9.0.0",))

    with pytest.raises(DataIntegrityError, match="does not match the registry value") as caught:
        load_verified_dataset(registry, DatasetStore(connection), "unit-synthetic")

    assert caught.value.field == "schema_version"


def test_verified_load_refuses_a_stored_row_that_violates_the_record_schema(
    connection: sqlite3.Connection, tmp_path: Path
) -> None:
    registry = _stored(connection, tmp_path, _dataset())
    connection.execute("UPDATE rounds SET map = ? WHERE round_id = ?", ("", "T-S01-R02"))

    with pytest.raises(DataIntegrityError) as caught:
        load_verified_dataset(registry, DatasetStore(connection), "unit-synthetic")

    assert (caught.value.row_index, caught.value.field) == (1, "map")


def test_verified_load_requires_both_the_registry_entry_and_the_stored_rows(
    connection: sqlite3.Connection, tmp_path: Path
) -> None:
    dataset = _dataset()
    registry = DatasetRegistry(tmp_path / "registry.json")
    store = DatasetStore(connection)

    with pytest.raises(NotFoundError, match="not in the registry"):
        load_verified_dataset(registry, store, "unit-synthetic")

    registry.register(dataset.header)
    with pytest.raises(NotFoundError, match="not in the database"):
        load_verified_dataset(registry, store, "unit-synthetic")

    with transaction(connection):
        store.insert_dataset(dataset)
    unregistered = DatasetRegistry(tmp_path / "empty-registry.json")
    with pytest.raises(NotFoundError, match="not in the registry"):
        load_verified_dataset(unregistered, store, "unit-synthetic")


@pytest.mark.parametrize(
    "hostile_id",
    ["x' OR '1'='1", "unit-synthetic'; DROP TABLE rounds; --", '" OR ""="', "%"],
)
def test_dataset_id_is_always_bound_as_a_parameter(
    connection: sqlite3.Connection, hostile_id: str
) -> None:
    store = DatasetStore(connection)
    with transaction(connection):
        store.insert_dataset(_dataset())

    assert store.find_header(hostile_id) is None
    with pytest.raises(NotFoundError):
        store.load_dataset(hostile_id)

    assert connection.execute("SELECT COUNT(*) FROM rounds").fetchone() == (6,)
    assert len(store.load_dataset("unit-synthetic").rounds) == 6
