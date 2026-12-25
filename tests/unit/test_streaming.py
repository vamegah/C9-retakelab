"""Bounded zstd JSONL reader tests using synthetic, non-source events."""

import hashlib
import json
from pathlib import Path

import pytest
import zstandard

from src.adapter.series_index import SeriesIndexEntry
from src.adapter.streaming import (
    SourceFileState,
    inspect_series_files,
    iter_jsonl_zstd,
    sha256_source_file,
)
from src.core.errors import DataIntegrityError, NotFoundError


def _entry(
    root: Path,
    *,
    feed_relative: str = "val/synthetic_events.jsonl.zst",
    supplement_relative: str | None = None,
) -> SeriesIndexEntry:
    return SeriesIndexEntry(
        series_id="TEST-SERIES-1",
        feed_path=root / feed_relative,
        ability_supplement_path=(root / supplement_relative if supplement_relative else None),
        event="SYNTHETIC Event",
        stage="SYNTHETIC Stage",
        scheduled_start=None,
        teams="SYNTHETIC A vs B",
    )


def _write_zstd_jsonl(path: Path, records: list[object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    compressor = zstandard.ZstdCompressor()
    encoded = b"".join(
        compressor.compress((json.dumps(record) + "\n").encode("utf-8")) for record in records
    )
    path.write_bytes(encoded)


def test_missing_feed_is_distinguished_from_undeclared_supplement(tmp_path: Path) -> None:
    status = inspect_series_files(tmp_path, _entry(tmp_path))

    assert status.event_feed.state == SourceFileState.MISSING
    assert status.event_feed.path == tmp_path / "val" / "synthetic_events.jsonl.zst"
    assert status.ability_supplement.state == SourceFileState.NOT_DECLARED
    assert status.ability_supplement.path is None


def test_missing_declared_supplement_is_reported_independently(tmp_path: Path) -> None:
    entry = _entry(
        tmp_path,
        supplement_relative="val-ability-supplements/synthetic_abilities.jsonl.zst",
    )

    status = inspect_series_files(tmp_path, entry)

    assert status.event_feed.state == SourceFileState.MISSING
    assert status.ability_supplement.state == SourceFileState.MISSING


def test_available_files_are_reported_without_reading_them(tmp_path: Path) -> None:
    entry = _entry(
        tmp_path,
        supplement_relative="val-ability-supplements/synthetic_abilities.jsonl.zst",
    )
    _write_zstd_jsonl(entry.feed_path, [{"event": "SYNTHETIC"}])
    assert entry.ability_supplement_path is not None
    _write_zstd_jsonl(entry.ability_supplement_path, [{"ability": "SYNTHETIC"}])

    status = inspect_series_files(tmp_path, entry)

    assert status.event_feed.state == SourceFileState.AVAILABLE
    assert status.ability_supplement.state == SourceFileState.AVAILABLE


def test_source_sha256_matches_compressed_bytes_without_decoding(tmp_path: Path) -> None:
    entry = _entry(tmp_path)
    _write_zstd_jsonl(entry.feed_path, [{"event": "SYNTHETIC"}])
    source_bytes = entry.feed_path.read_bytes()

    digest = sha256_source_file(
        tmp_path,
        entry.feed_path,
        feed_kind="event",
    )

    assert digest == hashlib.sha256(source_bytes).hexdigest()


def test_source_hash_reports_missing_declared_file(tmp_path: Path) -> None:
    entry = _entry(tmp_path)

    with pytest.raises(NotFoundError, match="does not exist"):
        sha256_source_file(
            tmp_path,
            entry.feed_path,
            feed_kind="event",
        )


def test_streams_json_objects_incrementally_and_preserves_zero_vs_null(tmp_path: Path) -> None:
    entry = _entry(tmp_path)
    _write_zstd_jsonl(entry.feed_path, [{"count": 0}, {"count": None}])

    stream = iter_jsonl_zstd(
        tmp_path,
        entry.feed_path,
        series_id=entry.series_id,
        feed_kind="event",
    )
    first = next(stream)

    assert first.row_index == 0
    assert first.payload["count"] == 0
    second = next(stream)
    assert second.row_index == 1
    assert second.payload["count"] is None
    with pytest.raises(StopIteration):
        next(stream)


def test_streams_multiple_concatenated_zstd_frames(tmp_path: Path) -> None:
    entry = _entry(tmp_path)
    _write_zstd_jsonl(entry.feed_path, [{"event": "SYNTHETIC-1"}, {"event": "SYNTHETIC-2"}])

    records = list(
        iter_jsonl_zstd(
            tmp_path,
            entry.feed_path,
            series_id=entry.series_id,
            feed_kind="event",
        )
    )

    assert [record.row_index for record in records] == [0, 1]
    assert [record.payload["event"] for record in records] == [
        "SYNTHETIC-1",
        "SYNTHETIC-2",
    ]


def test_streams_the_optional_ability_feed_as_jsonl(tmp_path: Path) -> None:
    entry = _entry(
        tmp_path,
        supplement_relative="val-ability-supplements/synthetic_abilities.jsonl.zst",
    )
    assert entry.ability_supplement_path is not None
    _write_zstd_jsonl(entry.ability_supplement_path, [{"ability": "SYNTHETIC"}])

    records = list(
        iter_jsonl_zstd(
            tmp_path,
            entry.ability_supplement_path,
            series_id=entry.series_id,
            feed_kind="ability",
        )
    )

    assert records[0].payload["ability"] == "SYNTHETIC"


def test_missing_feed_raises_explicit_error_when_streaming(tmp_path: Path) -> None:
    entry = _entry(tmp_path)

    with pytest.raises(NotFoundError, match="does not exist"):
        list(
            iter_jsonl_zstd(
                tmp_path,
                entry.feed_path,
                series_id=entry.series_id,
                feed_kind="event",
            )
        )


def test_path_traversal_is_rejected_even_for_manually_built_entries(tmp_path: Path) -> None:
    entry = _entry(tmp_path, feed_relative="val/../val/escape.jsonl.zst")

    with pytest.raises(DataIntegrityError, match="path traversal"):
        inspect_series_files(tmp_path, entry)


def test_invalid_json_reports_its_source_line_index(tmp_path: Path) -> None:
    entry = _entry(tmp_path)
    entry.feed_path.parent.mkdir(parents=True)
    entry.feed_path.write_bytes(zstandard.ZstdCompressor().compress(b'{"ok": true}\nnot-json\n'))

    with pytest.raises(DataIntegrityError) as caught:
        list(
            iter_jsonl_zstd(
                tmp_path,
                entry.feed_path,
                series_id=entry.series_id,
                feed_kind="event",
            )
        )

    assert (caught.value.row_index, caught.value.field) == (1, "event")


def test_non_object_json_is_rejected(tmp_path: Path) -> None:
    entry = _entry(tmp_path)
    _write_zstd_jsonl(entry.feed_path, [["not", "an", "event"]])

    with pytest.raises(DataIntegrityError, match="must contain JSON objects"):
        list(
            iter_jsonl_zstd(
                tmp_path,
                entry.feed_path,
                series_id=entry.series_id,
                feed_kind="event",
            )
        )


def test_invalid_zstd_stream_is_reported_as_corrupt_data(tmp_path: Path) -> None:
    entry = _entry(tmp_path)
    entry.feed_path.parent.mkdir(parents=True)
    entry.feed_path.write_bytes(b"not a zstd stream")

    with pytest.raises(DataIntegrityError, match="not a valid zstd stream"):
        list(
            iter_jsonl_zstd(
                tmp_path,
                entry.feed_path,
                series_id=entry.series_id,
                feed_kind="event",
            )
        )
