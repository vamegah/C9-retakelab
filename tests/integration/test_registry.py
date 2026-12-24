"""File-backed dataset registry (FR-1, NFR-6)."""

import json
from pathlib import Path
from typing import Any

import pytest

from src.adapter.registry import REGISTRY_VERSION, DatasetRegistry
from src.core.datasets import Dataset, parse_dataset_document, parse_rounds
from src.core.errors import DataIntegrityError, NotFoundError
from tests.helpers import make_document


def _dataset(dataset_id: str = "unit-synthetic", n: int = 4) -> Dataset:
    return parse_dataset_document(make_document(n, dataset_id=dataset_id))


def _write_raw(path: Path, document: Any) -> None:
    path.write_text(json.dumps(document), encoding="utf-8")


def test_missing_registry_file_is_an_empty_registry(tmp_path: Path) -> None:
    registry = DatasetRegistry(tmp_path / "registry.json")

    assert registry.entries() == {}
    assert registry.find("anything") is None
    assert not (tmp_path / "registry.json").exists()


def test_register_writes_the_nfr6_header_block(tmp_path: Path) -> None:
    path = tmp_path / "data" / "registry.json"
    dataset = _dataset()

    assert DatasetRegistry(path).register(dataset.header) is True

    document = json.loads(path.read_text(encoding="utf-8"))
    assert document["registry_version"] == REGISTRY_VERSION
    assert document["datasets"] == [dataset.header.model_dump(mode="json")]
    assert {"dataset_id", "schema_version", "sha256", "row_count", "synthetic", "created_at"} <= (
        set(document["datasets"][0])
    )
    assert DatasetRegistry(path).get("unit-synthetic") == dataset.header


def test_registry_file_is_deterministic_lf_text_sorted_by_dataset_id(tmp_path: Path) -> None:
    path = tmp_path / "registry.json"
    registry = DatasetRegistry(path)
    registry.register(_dataset("zeta").header)
    registry.register(_dataset("alpha").header)

    raw = path.read_bytes()
    assert b"\r" not in raw and raw.endswith(b"}\n")
    assert [entry["dataset_id"] for entry in json.loads(raw)["datasets"]] == ["alpha", "zeta"]

    other = tmp_path / "other.json"
    reordered = DatasetRegistry(other)
    reordered.register(_dataset("alpha").header)
    reordered.register(_dataset("zeta").header)
    assert other.read_bytes() == raw
    assert list(tmp_path.glob("*.tmp")) == []


def test_registering_the_identical_entry_again_writes_nothing(tmp_path: Path) -> None:
    path = tmp_path / "registry.json"
    registry = DatasetRegistry(path)
    registry.register(_dataset().header)
    before = (path.read_bytes(), path.stat().st_mtime_ns)

    assert registry.register(_dataset().header) is False
    assert (path.read_bytes(), path.stat().st_mtime_ns) == before


def test_registering_different_content_under_the_same_id_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "registry.json"
    registry = DatasetRegistry(path)
    registry.register(_dataset(n=4).header)
    before = path.read_bytes()

    with pytest.raises(DataIntegrityError, match="already registered with different content") as c:
        registry.register(_dataset(n=5).header)

    assert c.value.code == "C9-DATA-001"
    assert c.value.field == "sha256"
    assert "new dataset_id" in c.value.remediation
    assert path.read_bytes() == before


def test_unknown_dataset_is_a_not_found_error_with_the_ingest_command(tmp_path: Path) -> None:
    with pytest.raises(NotFoundError, match="'missing' is not in the registry") as caught:
        DatasetRegistry(tmp_path / "registry.json").get("missing")

    assert caught.value.code == "C9-NOTFOUND-006"
    assert "ingest --source fixture --dataset-id missing" in caught.value.remediation


def test_verify_accepts_the_registered_dataset_and_refuses_changed_data(tmp_path: Path) -> None:
    registry = DatasetRegistry(tmp_path / "registry.json")
    dataset = _dataset()
    registry.register(dataset.header)

    registry.verify(dataset)

    changed_rows = make_document(4)["rounds"]
    changed_rows[0]["retake_won"] = not changed_rows[0]["retake_won"]
    tampered = Dataset(
        header=dataset.header,
        rounds=parse_rounds(changed_rows),
        buy_records=dataset.buy_records,
    )
    with pytest.raises(DataIntegrityError) as caught:
        registry.verify(tampered)
    assert caught.value.field == "sha256"

    with pytest.raises(NotFoundError):
        registry.verify(_dataset("never-registered"))


def test_dataset_whose_header_differs_from_the_registry_entry_is_refused(tmp_path: Path) -> None:
    registry = DatasetRegistry(tmp_path / "registry.json")
    registry.register(_dataset(n=4).header)

    with pytest.raises(DataIntegrityError) as caught:
        registry.verify(_dataset(n=5))

    assert caught.value.field == "sha256"
    assert "does not match the registry value" in str(caught.value)


@pytest.mark.parametrize(
    ("content", "field"),
    [
        ("{not json", "registry"),
        ("[]", "registry"),
        ('{"datasets": []}', "registry"),
        ('{"registry_version": 1, "datasets": [], "extra": 1}', "registry"),
        ('{"registry_version": 2, "datasets": []}', "registry_version"),
        ('{"registry_version": 1, "datasets": {}}', "datasets"),
    ],
)
def test_malformed_registry_file_is_refused(tmp_path: Path, content: str, field: str) -> None:
    path = tmp_path / "registry.json"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(DataIntegrityError) as caught:
        DatasetRegistry(path).entries()

    assert caught.value.field == field
    assert str(caught.value).startswith("registry registry.json: ")


def test_invalid_registry_entry_is_reported_with_its_index_and_field(tmp_path: Path) -> None:
    path = tmp_path / "registry.json"
    good = _dataset().header.model_dump(mode="json")
    bad = {**_dataset("second").header.model_dump(mode="json"), "sha256": "short"}
    _write_raw(path, {"registry_version": 1, "datasets": [good, bad]})

    with pytest.raises(DataIntegrityError, match=r"datasets\[1\]: header.sha256") as caught:
        DatasetRegistry(path).entries()

    assert (caught.value.row_index, caught.value.field) == (1, "sha256")


def test_duplicate_dataset_id_in_the_registry_file_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "registry.json"
    entry = _dataset().header.model_dump(mode="json")
    _write_raw(path, {"registry_version": 1, "datasets": [entry, entry]})

    with pytest.raises(DataIntegrityError, match="duplicate dataset_id") as caught:
        DatasetRegistry(path).entries()

    assert (caught.value.row_index, caught.value.field) == (1, "dataset_id")


def test_register_refuses_to_overwrite_a_corrupt_registry(tmp_path: Path) -> None:
    path = tmp_path / "registry.json"
    path.write_text("{not json", encoding="utf-8")

    with pytest.raises(DataIntegrityError):
        DatasetRegistry(path).register(_dataset().header)

    assert path.read_text(encoding="utf-8") == "{not json"
