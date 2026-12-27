"""Configured-source validation for FR-34 metadata projection."""

import os
from pathlib import Path

import pytest

from src.adapter.metadata import load_metadata
from src.adapter.segments import load_competition_segments
from src.adapter.series_index import read_series_index
from src.core.eligibility import assess_game

_DATA_DIR = os.environ.get("STL_DATA_DIR")
pytestmark = pytest.mark.skipif(not _DATA_DIR, reason="requires configured external GRID source")


def test_configured_source_projection_covers_indexed_series_and_game_sessions() -> None:
    assert _DATA_DIR is not None
    root = Path(_DATA_DIR)
    entries = read_series_index(root)
    catalog = load_metadata(root)
    segments = load_competition_segments(root)

    indexed_series = {entry.series_id for entry in entries}
    projected_series = {segment.series_id for segment in segments}
    expected_sessions = {
        (
            eligibility.title,
            eligibility.series_id,
            eligibility.game_id,
            eligibility.session,
            eligibility.session_valid,
            eligibility.finished,
        )
        for row in catalog.games.values()
        if row.get("title") == "val"
        for eligibility in (assess_game(row),)
    }
    projected_sessions = {
        (
            segment.title,
            segment.series_id,
            segment.game_id,
            segment.session,
            segment.session_valid,
            segment.finished,
        )
        for segment in segments
        if segment.game_id is not None
    }

    assert projected_series == indexed_series
    assert projected_sessions == expected_sessions
    assert all(segment.title == "val" for segment in segments)
