"""Dynamic series discovery from the external GRID starter repository (FR-28)."""

import csv
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath

from src.core.errors import ConfigError, DataIntegrityError, NotFoundError

REQUIRED_COLUMNS = frozenset({"series_id", "file"})


@dataclass(frozen=True)
class SeriesIndexEntry:
    series_id: str
    feed_path: Path
    ability_supplement_path: Path | None
    event: str | None
    stage: str | None
    scheduled_start: str | None
    teams: str | None


def _resolve_index_path(root: Path, relative_path: str, *, row_index: int, field: str) -> Path:
    if not relative_path or relative_path.strip() != relative_path:
        raise DataIntegrityError(
            f"series.csv row {row_index}: {field} must be a non-empty relative path",
            row_index=row_index,
            field=field,
        )

    windows_path = PureWindowsPath(relative_path)
    posix_path = PurePosixPath(relative_path.replace("\\", "/"))
    if (
        windows_path.is_absolute()
        or windows_path.drive
        or posix_path.is_absolute()
        or ".." in posix_path.parts
        or not posix_path.parts
        or posix_path.parts[0] != ("val" if field == "file" else "val-ability-supplements")
    ):
        raise DataIntegrityError(
            f"series.csv row {row_index}: {field} path is outside its permitted source directory",
            row_index=row_index,
            field=field,
        )

    candidate = root.joinpath(*posix_path.parts).resolve(strict=False)
    if not candidate.is_relative_to(root):
        raise DataIntegrityError(
            f"series.csv row {row_index}: {field} path escapes STL_DATA_DIR",
            row_index=row_index,
            field=field,
        )
    return candidate


def _optional_value(row: dict[str, str], field: str) -> str | None:
    value = row.get(field)
    return value if value else None


def read_series_index(data_dir: Path) -> list[SeriesIndexEntry]:
    """Read every row in ``val/series.csv`` without requiring feed files to exist yet."""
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

    index_path = (root / "val" / "series.csv").resolve(strict=False)
    if not index_path.is_relative_to(root):
        raise DataIntegrityError(
            "STL_DATA_DIR: val/series.csv resolves outside the configured source root",
            field="series.csv",
        )

    entries: list[SeriesIndexEntry] = []
    seen_series_ids: set[str] = set()
    try:
        with index_path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream, strict=True)
            headers = next(reader, None)
            if not headers:
                raise DataIntegrityError("series.csv is empty or has no header", field="header")
            if len(headers) != len(set(headers)):
                raise DataIntegrityError(
                    "series.csv contains duplicate column names", field="header"
                )
            missing = REQUIRED_COLUMNS - set(headers)
            if missing:
                raise DataIntegrityError(
                    f"series.csv is missing required columns: {', '.join(sorted(missing))}",
                    field="header",
                )

            for row_index, values in enumerate(reader):
                if len(values) != len(headers):
                    raise DataIntegrityError(
                        f"series.csv row {row_index}: column count does not match the header",
                        row_index=row_index,
                        field="row",
                    )
                row = dict(zip(headers, values, strict=True))
                series_id = row["series_id"]
                if not series_id or series_id.strip() != series_id:
                    raise DataIntegrityError(
                        f"series.csv row {row_index}: series_id must be non-empty without padding",
                        row_index=row_index,
                        field="series_id",
                    )
                if series_id in seen_series_ids:
                    raise DataIntegrityError(
                        f"series.csv row {row_index}: duplicate series_id {series_id!r}",
                        row_index=row_index,
                        field="series_id",
                    )
                seen_series_ids.add(series_id)

                feed_path = _resolve_index_path(
                    root, row["file"], row_index=row_index, field="file"
                )
                supplement_value = row.get("ability_supplement", "")
                supplement_path = (
                    _resolve_index_path(
                        root,
                        supplement_value,
                        row_index=row_index,
                        field="ability_supplement",
                    )
                    if supplement_value
                    else None
                )
                entries.append(
                    SeriesIndexEntry(
                        series_id=series_id,
                        feed_path=feed_path,
                        ability_supplement_path=supplement_path,
                        event=_optional_value(row, "event"),
                        stage=_optional_value(row, "stage"),
                        scheduled_start=_optional_value(row, "scheduled_start"),
                        teams=_optional_value(row, "teams"),
                    )
                )
    except FileNotFoundError as exc:
        raise NotFoundError(
            f"GRID series index {index_path} does not exist",
            remediation="Check that STL_DATA_DIR points to the GRID starter repository.",
        ) from exc
    except UnicodeDecodeError as exc:
        raise DataIntegrityError("series.csv is not valid UTF-8", field="document") from exc
    except csv.Error as exc:
        raise DataIntegrityError(f"series.csv is malformed: {exc}", field="document") from exc
    except OSError as exc:
        raise ConfigError(f"series.csv: cannot read {index_path}") from exc

    return entries
