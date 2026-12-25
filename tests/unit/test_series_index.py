"""Dynamic series discovery tests using synthetic, non-source index rows."""

import csv
from pathlib import Path

import pytest

from src.adapter.series_index import read_series_index
from src.core.errors import DataIntegrityError, NotFoundError

HEADERS = (
    "series_id",
    "event",
    "stage",
    "scheduled_start",
    "teams",
    "file",
    "ability_supplement",
)


def _write_index(root: Path, rows: list[dict[str, str]]) -> Path:
    index = root / "val" / "series.csv"
    index.parent.mkdir(parents=True, exist_ok=True)
    with index.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=HEADERS)
        writer.writeheader()
        writer.writerows(rows)
    return index


def _synthetic_row(series_id: str, *, event: str, file: str) -> dict[str, str]:
    return {
        "series_id": series_id,
        "event": event,
        "stage": "SYNTHETIC: Group Stage",
        "scheduled_start": "2030-01-01T00:00:00Z",
        "teams": "SYNTHETIC: North vs South",
        "file": file,
        "ability_supplement": "",
    }


def test_discovers_all_synthetic_series_and_optional_supplements(tmp_path: Path) -> None:
    rows = [
        _synthetic_row(
            "TEST-SERIES-01",
            event="SYNTHETIC: Americas Competition",
            file="val/events_test_01.jsonl.zst",
        ),
        _synthetic_row(
            "TEST-SERIES-02",
            event="SYNTHETIC: Pacific Competition",
            file="val/events_test_02.jsonl.zst",
        ),
    ]
    rows[1]["ability_supplement"] = "val-ability-supplements/test_02.jsonl.zst"
    _write_index(tmp_path, rows)

    entries = read_series_index(tmp_path)

    assert [entry.series_id for entry in entries] == ["TEST-SERIES-01", "TEST-SERIES-02"]
    assert [entry.event for entry in entries] == [
        "SYNTHETIC: Americas Competition",
        "SYNTHETIC: Pacific Competition",
    ]
    assert entries[0].ability_supplement_path is None
    assert entries[1].ability_supplement_path == (
        tmp_path / "val-ability-supplements" / "test_02.jsonl.zst"
    )
    assert entries[0].feed_path == tmp_path / "val" / "events_test_01.jsonl.zst"
    assert not entries[0].feed_path.exists()


def test_new_index_rows_are_discovered_without_code_changes(tmp_path: Path) -> None:
    index = _write_index(
        tmp_path,
        [_synthetic_row("TEST-SERIES-01", event="SYNTHETIC: Event", file="val/one.zst")],
    )
    assert len(read_series_index(tmp_path)) == 1

    with index.open("a", encoding="utf-8", newline="") as stream:
        csv.DictWriter(stream, fieldnames=HEADERS).writerow(
            _synthetic_row("TEST-SERIES-02", event="SYNTHETIC: New Event", file="val/two.zst")
        )

    assert [entry.series_id for entry in read_series_index(tmp_path)] == [
        "TEST-SERIES-01",
        "TEST-SERIES-02",
    ]


def test_missing_series_index_is_reported(tmp_path: Path) -> None:
    with pytest.raises(NotFoundError, match="series.csv does not exist"):
        read_series_index(tmp_path)


@pytest.mark.parametrize(
    "file_path",
    ["../outside.zst", "val/../../outside.zst", "C:\\outside\\feed.zst", "/outside/feed.zst"],
)
def test_rejects_feed_paths_outside_the_val_directory(tmp_path: Path, file_path: str) -> None:
    _write_index(
        tmp_path,
        [_synthetic_row("TEST-SERIES-01", event="SYNTHETIC: Event", file=file_path)],
    )

    with pytest.raises(DataIntegrityError) as caught:
        read_series_index(tmp_path)

    assert (caught.value.row_index, caught.value.field) == (0, "file")


def test_rejects_ability_supplement_path_outside_its_directory(tmp_path: Path) -> None:
    row = _synthetic_row("TEST-SERIES-01", event="SYNTHETIC: Event", file="val/feed.zst")
    row["ability_supplement"] = "../outside.zst"
    _write_index(tmp_path, [row])

    with pytest.raises(DataIntegrityError) as caught:
        read_series_index(tmp_path)

    assert (caught.value.row_index, caught.value.field) == (0, "ability_supplement")


def test_duplicate_series_ids_are_reported_with_the_offending_row(tmp_path: Path) -> None:
    _write_index(
        tmp_path,
        [
            _synthetic_row("TEST-SERIES-01", event="SYNTHETIC: Event", file="val/one.zst"),
            _synthetic_row("TEST-SERIES-01", event="SYNTHETIC: Event", file="val/two.zst"),
        ],
    )

    with pytest.raises(DataIntegrityError) as caught:
        read_series_index(tmp_path)

    assert (caught.value.row_index, caught.value.field) == (1, "series_id")


def test_missing_required_column_is_rejected(tmp_path: Path) -> None:
    index = tmp_path / "val" / "series.csv"
    index.parent.mkdir(parents=True)
    index.write_text("event,file\nSYNTHETIC: Event,val/feed.zst\n", encoding="utf-8")

    with pytest.raises(DataIntegrityError, match="series_id"):
        read_series_index(tmp_path)


def test_inconsistent_csv_row_is_not_silently_discarded(tmp_path: Path) -> None:
    index = _write_index(
        tmp_path,
        [_synthetic_row("TEST-SERIES-01", event="SYNTHETIC: Event", file="val/feed.zst")],
    )
    with index.open("a", encoding="utf-8", newline="") as stream:
        stream.write("TEST-SERIES-02,SYNTHETIC: Event\n")

    with pytest.raises(DataIntegrityError) as caught:
        read_series_index(tmp_path)

    assert (caught.value.row_index, caught.value.field) == (1, "row")
