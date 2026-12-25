"""Local GRID starter-repository adapter boundary (FR-1, FR-28–31, ADR-0001)."""

from collections.abc import Iterator
from pathlib import Path
from typing import NoReturn

from src.adapter.series_index import SeriesIndexEntry, read_series_index
from src.adapter.streaming import (
    FeedKind,
    SeriesSourceStatus,
    StreamedJSONRecord,
    inspect_series_files,
    iter_jsonl_zstd,
    sha256_source_file,
)
from src.core.errors import NotConfigured, NotFoundError
from src.core.records import BuyRecord, RoundRecord, SeriesRef


class GridSourceReader:
    """File-only boundary for the external starter repository."""

    def __init__(self, data_dir: Path) -> None:
        self._data_dir = data_dir

    def discover_series(self) -> list[SeriesIndexEntry]:
        return read_series_index(self._data_dir)

    def inspect_series(self, entry: SeriesIndexEntry) -> SeriesSourceStatus:
        return inspect_series_files(self._data_dir, entry)

    def sha256(self, path: Path, *, feed_kind: FeedKind) -> str:
        return sha256_source_file(self._data_dir, path, feed_kind=feed_kind)

    def stream(
        self, path: Path, *, series_id: str, feed_kind: FeedKind
    ) -> Iterator[StreamedJSONRecord]:
        return iter_jsonl_zstd(
            self._data_dir,
            path,
            series_id=series_id,
            feed_kind=feed_kind,
        )


class GridAdapter:
    """Exposes the v1 adapter methods over dynamically discovered local series."""

    def __init__(self, data_dir: Path) -> None:
        self._source = GridSourceReader(data_dir)

    def _require_known_series(self, series_id: str) -> None:
        if not any(entry.series_id == series_id for entry in self._source.discover_series()):
            raise NotFoundError(f"series {series_id!r} is not in the configured GRID index")

    def _reconstruction_not_configured(self) -> NoReturn:
        raise NotConfigured(
            "grid source: event reconstruction is not implemented yet (FR-32)",
            remediation=(
                "Use fixture analytics until the approved GRID reconstruction phase is complete."
            ),
        )

    def list_series(self, league: str, season: str) -> list[SeriesRef]:
        """List all indexed VALORANT series; this source has no league/season filter fields."""
        return [SeriesRef(series_id=entry.series_id) for entry in self._source.discover_series()]

    def get_rounds(self, series_id: str) -> list[RoundRecord]:
        self._require_known_series(series_id)
        self._reconstruction_not_configured()

    def get_economy(self, series_id: str) -> list[BuyRecord]:
        self._require_known_series(series_id)
        self._reconstruction_not_configured()
