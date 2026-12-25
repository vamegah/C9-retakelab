"""Optional one-record smoke test for the locally configured GRID source."""

import os
from contextlib import closing
from pathlib import Path

import pytest

from src.adapter.series_index import read_series_index
from src.adapter.streaming import SourceFileState, inspect_series_files, iter_jsonl_zstd


@pytest.mark.skipif(
    not os.environ.get("STL_DATA_DIR"),
    reason="set STL_DATA_DIR to the external starter repository for this source-data check",
)
def test_configured_event_feeds_are_streamed_or_reported_missing() -> None:
    data_dir = Path(os.environ["STL_DATA_DIR"]).resolve(strict=True)
    entries = read_series_index(data_dir)
    statuses = [(entry, inspect_series_files(data_dir, entry)) for entry in entries]
    assert statuses

    available = next(
        (
            (entry, status.event_feed.path)
            for entry, status in statuses
            if status.event_feed.state == SourceFileState.AVAILABLE
        ),
        None,
    )
    if available is None:
        assert all(status.event_feed.state == SourceFileState.MISSING for _, status in statuses)
        return

    entry, feed_path = available
    assert feed_path is not None
    with closing(
        iter_jsonl_zstd(
            data_dir,
            feed_path,
            series_id=entry.series_id,
            feed_kind="event",
        )
    ) as records:
        record = next(records)
    assert record.row_index == 0
    assert isinstance(record.payload, dict)
