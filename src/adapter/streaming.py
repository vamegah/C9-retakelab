"""Bounded streaming readers for GRID event and ability JSONL feeds (FR-31)."""

import hashlib
import io
import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Literal

import zstandard

from src.adapter.series_index import SeriesIndexEntry
from src.core.errors import ConfigError, DataIntegrityError, NotFoundError

FeedKind = Literal["event", "ability"]


class SourceFileState(StrEnum):
    AVAILABLE = "AVAILABLE"
    MISSING = "MISSING"
    NOT_DECLARED = "NOT_DECLARED"


@dataclass(frozen=True)
class SourceFileStatus:
    path: Path | None
    state: SourceFileState


@dataclass(frozen=True)
class SeriesSourceStatus:
    series_id: str
    event_feed: SourceFileStatus
    ability_supplement: SourceFileStatus


@dataclass(frozen=True)
class StreamedJSONRecord:
    row_index: int
    payload: Mapping[str, object]


def _source_path(root: Path, path: Path, *, expected_directory: str, field: str) -> Path:
    if ".." in path.parts:
        raise DataIntegrityError(f"{field}: path traversal is forbidden", field=field)
    candidate_input = path if path.is_absolute() else root / path
    candidate = candidate_input.resolve(strict=False)
    try:
        relative = candidate.relative_to(root)
    except ValueError as exc:
        raise DataIntegrityError(
            f"{field}: source path escapes STL_DATA_DIR",
            field=field,
        ) from exc

    if not relative.parts or relative.parts[0] != expected_directory:
        raise DataIntegrityError(
            f"{field}: source path must be under {expected_directory}/",
            field=field,
        )
    if candidate.exists() and not candidate.is_file():
        raise DataIntegrityError(f"{field}: source path is not a file", field=field)
    return candidate


def _file_status(
    root: Path, path: Path | None, *, expected_directory: str, field: str
) -> SourceFileStatus:
    if path is None:
        return SourceFileStatus(path=None, state=SourceFileState.NOT_DECLARED)
    candidate = _source_path(root, path, expected_directory=expected_directory, field=field)
    state = SourceFileState.AVAILABLE if candidate.is_file() else SourceFileState.MISSING
    return SourceFileStatus(path=candidate, state=state)


def inspect_series_files(data_dir: Path, entry: SeriesIndexEntry) -> SeriesSourceStatus:
    """Report each declared file independently; missing data is never silently skipped."""
    try:
        root = data_dir.resolve(strict=True)
    except FileNotFoundError as exc:
        raise NotFoundError(
            f"STL_DATA_DIR {data_dir} does not exist",
            remediation="Set STL_DATA_DIR to the external GRID starter repository root.",
        ) from exc
    except OSError as exc:
        raise ConfigError(f"STL_DATA_DIR: cannot access {data_dir}") from exc

    if not root.is_dir():
        raise ConfigError(f"STL_DATA_DIR: {data_dir} must be a directory")

    return SeriesSourceStatus(
        series_id=entry.series_id,
        event_feed=_file_status(root, entry.feed_path, expected_directory="val", field="file"),
        ability_supplement=_file_status(
            root,
            entry.ability_supplement_path,
            expected_directory="val-ability-supplements",
            field="ability_supplement",
        ),
    )


def sha256_source_file(
    data_dir: Path,
    path: Path,
    *,
    feed_kind: FeedKind,
) -> str:
    """Hash the compressed source bytes in bounded reads without buffering the file."""
    try:
        root = data_dir.resolve(strict=True)
    except FileNotFoundError as exc:
        raise NotFoundError(
            f"STL_DATA_DIR {data_dir} does not exist",
            remediation="Set STL_DATA_DIR to the external GRID starter repository root.",
        ) from exc
    except OSError as exc:
        raise ConfigError(f"STL_DATA_DIR: cannot access {data_dir}") from exc

    if not root.is_dir():
        raise ConfigError(f"STL_DATA_DIR: {data_dir} must be a directory")
    expected_directory = "val" if feed_kind == "event" else "val-ability-supplements"
    source_path = _source_path(
        root,
        path,
        expected_directory=expected_directory,
        field=feed_kind,
    )
    if not source_path.is_file():
        raise NotFoundError(
            f"{feed_kind} feed {source_path.name} does not exist",
            remediation="Check the series index and record the missing feed as an exclusion.",
        )
    try:
        with source_path.open("rb") as source:
            return hashlib.file_digest(source, "sha256").hexdigest()
    except OSError as exc:
        raise ConfigError(f"{feed_kind} feed cannot be read") from exc


def iter_jsonl_zstd(
    data_dir: Path,
    path: Path,
    *,
    series_id: str,
    feed_kind: FeedKind,
) -> Iterator[StreamedJSONRecord]:
    """Yield one validated JSON object per line from one compressed source file."""
    try:
        root = data_dir.resolve(strict=True)
    except FileNotFoundError as exc:
        raise NotFoundError(
            f"STL_DATA_DIR {data_dir} does not exist",
            remediation="Set STL_DATA_DIR to the external GRID starter repository root.",
        ) from exc
    except OSError as exc:
        raise ConfigError(f"STL_DATA_DIR: cannot access {data_dir}") from exc

    if not root.is_dir():
        raise ConfigError(f"STL_DATA_DIR: {data_dir} must be a directory")

    expected_directory = "val" if feed_kind == "event" else "val-ability-supplements"
    source_path = _source_path(
        root,
        path,
        expected_directory=expected_directory,
        field=feed_kind,
    )
    if not source_path.exists():
        raise NotFoundError(
            f"{feed_kind} feed for series {series_id} does not exist",
            remediation="Check the series index and record the missing feed as an exclusion.",
        )

    row_index = 0
    try:
        with source_path.open("rb") as compressed_stream:
            decompressor = zstandard.ZstdDecompressor()
            with decompressor.stream_reader(compressed_stream, read_across_frames=True) as decoded:
                with io.TextIOWrapper(decoded, encoding="utf-8", newline="") as text_stream:
                    for row_index, line in enumerate(text_stream):
                        try:
                            payload = json.loads(line)
                        except json.JSONDecodeError as exc:
                            raise DataIntegrityError(
                                f"{feed_kind} feed for series {series_id} has invalid JSON",
                                row_index=row_index,
                                field=feed_kind,
                            ) from exc
                        if not isinstance(payload, dict) or not all(
                            isinstance(key, str) for key in payload
                        ):
                            raise DataIntegrityError(
                                f"{feed_kind} feed for series {series_id} "
                                "must contain JSON objects",
                                row_index=row_index,
                                field=feed_kind,
                            )
                        yield StreamedJSONRecord(row_index=row_index, payload=payload)
    except UnicodeDecodeError as exc:
        raise DataIntegrityError(
            f"{feed_kind} feed for series {series_id} is not valid UTF-8",
            row_index=row_index,
            field=feed_kind,
        ) from exc
    except zstandard.ZstdError as exc:
        raise DataIntegrityError(
            f"{feed_kind} feed for series {series_id} is not a valid zstd stream",
            row_index=row_index,
            field=feed_kind,
        ) from exc
    except OSError as exc:
        raise ConfigError(f"{feed_kind} feed for series {series_id} cannot be read") from exc
