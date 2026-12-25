"""Optional full-index check against a local, licensed starter repository."""

import csv
import os
from pathlib import Path

import pytest

from src.adapter.series_index import read_series_index


@pytest.mark.skipif(
    not os.environ.get("STL_DATA_DIR"),
    reason="set STL_DATA_DIR to the external starter repository for this source-data check",
)
def test_discovers_every_series_in_the_configured_starter_index() -> None:
    data_dir = Path(os.environ["STL_DATA_DIR"]).resolve(strict=True)
    index_path = data_dir / "val" / "series.csv"

    with index_path.open("r", encoding="utf-8-sig", newline="") as stream:
        expected_count = sum(1 for _ in csv.DictReader(stream))

    entries = read_series_index(data_dir)

    assert expected_count > 0
    assert len(entries) == expected_count
    assert len({entry.series_id for entry in entries}) == expected_count
    assert all(entry.feed_path.is_relative_to(data_dir) for entry in entries)
    assert all(
        entry.ability_supplement_path is None
        or entry.ability_supplement_path.is_relative_to(data_dir)
        for entry in entries
    )
