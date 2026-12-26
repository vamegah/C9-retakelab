"""Bounded real-source checks for independently reconstructed feed sessions (FR-32)."""

import os
from collections import defaultdict
from pathlib import Path

import pytest

from src.adapter.grid import GridSourceReader
from src.adapter.metadata import load_metadata
from src.adapter.series_index import read_series_index
from src.core.reconstruction import reconstruct_feed_sessions


@pytest.mark.skipif(
    not os.environ.get("STL_DATA_DIR"),
    reason="set STL_DATA_DIR to the external starter repository for this source-data check",
)
def test_configured_multisession_feed_restarts_sequence_independently() -> None:
    data_dir = Path(os.environ["STL_DATA_DIR"]).resolve(strict=True)
    catalog = load_metadata(data_dir)
    sessions_by_series: dict[str, set[str]] = defaultdict(set)
    for row in catalog.games.values():
        if row.get("title") == "val":
            series_id = row.get("series_id")
            session = row.get("session")
            if series_id is not None and session is not None:
                sessions_by_series[series_id].add(session)

    indexed = {entry.series_id: entry for entry in read_series_index(data_dir)}
    series_id = next(
        series_id
        for series_id in sorted(sessions_by_series)
        if len(sessions_by_series[series_id]) > 1 and series_id in indexed
    )
    entry = indexed[series_id]
    source = GridSourceReader(data_dir)
    records = source.stream(entry.feed_path, series_id=series_id, feed_kind="event")

    sessions = tuple(
        reconstruct_feed_sessions((record.payload for record in records), series_id=series_id)
    )

    assert len(sessions) == len(sessions_by_series[series_id])
    assert [session.session_number for session in sessions] == list(range(1, len(sessions) + 1))
    assert all(session.first_sequence_number == 1 for session in sessions)
    assert all(session.feed_ended for session in sessions)
