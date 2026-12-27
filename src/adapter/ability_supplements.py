"""Validated, bounded reader for the GRID VALORANT ability supplement (FR-31, FR-37)."""

from collections.abc import Iterator, Mapping
from pathlib import Path

from src.adapter.series_index import SeriesIndexEntry
from src.adapter.streaming import iter_jsonl_zstd, sha256_source_file
from src.core.ability_metrics import AbilitySupplementEvidence
from src.core.errors import DataIntegrityError, ValidationError
from src.core.metric_vectors import Vector3


def _required_text(payload: Mapping[str, object], key: str, *, row_index: int) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value or value.strip() != value:
        raise DataIntegrityError(
            f"ability supplement row {row_index}: {key} must be non-empty text",
            row_index=row_index,
            field=key,
        )
    return value


def _optional_text(payload: Mapping[str, object], key: str, *, row_index: int) -> str | None:
    if key not in payload:
        raise DataIntegrityError(
            f"ability supplement row {row_index}: {key} is required",
            row_index=row_index,
            field=key,
        )
    value = payload[key]
    if value is None:
        return None
    if not isinstance(value, str) or not value or value.strip() != value:
        raise DataIntegrityError(
            f"ability supplement row {row_index}: {key} must be text or null",
            row_index=row_index,
            field=key,
        )
    return value


def _vector(value: object, *, field: str, row_index: int) -> Vector3 | None:
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise DataIntegrityError(
            f"ability supplement row {row_index}: {field} must be an object or null",
            row_index=row_index,
            field=field,
        )
    components: list[float] = []
    for axis in ("x", "y", "z"):
        component = value.get(axis)
        if isinstance(component, bool) or not isinstance(component, (int, float)):
            raise DataIntegrityError(
                f"ability supplement row {row_index}: {field}.{axis} must be numeric",
                row_index=row_index,
                field=f"{field}.{axis}",
            )
        components.append(float(component))
    try:
        return Vector3(*components)
    except ValidationError as exc:
        raise DataIntegrityError(
            f"ability supplement row {row_index}: {field} contains a non-finite value",
            row_index=row_index,
            field=field,
        ) from exc


def read_ability_supplements(
    data_dir: Path, entry: SeriesIndexEntry
) -> Iterator[AbilitySupplementEvidence]:
    """Stream one declared supplement; no file is copied or materialized."""
    if entry.ability_supplement_path is None:
        return
    source_sha256 = sha256_source_file(data_dir, entry.ability_supplement_path, feed_kind="ability")
    for record in iter_jsonl_zstd(
        data_dir,
        entry.ability_supplement_path,
        series_id=entry.series_id,
        feed_kind="ability",
    ):
        payload = record.payload
        row_index = record.row_index
        series_id = _required_text(payload, "series_id", row_index=row_index)
        if series_id != entry.series_id:
            raise DataIntegrityError(
                f"ability supplement row {row_index}: series_id does not match the index",
                row_index=row_index,
                field="series_id",
            )
        event_id = _optional_text(payload, "grid_event_id", row_index=row_index)
        game_id = _required_text(payload, "game_id", row_index=row_index)
        participant_id = _required_text(payload, "player_id", row_index=row_index)
        occurred_at = _required_text(payload, "occurred_at", row_index=row_index)
        in_grid = payload.get("in_grid")
        if type(in_grid) is not bool:
            raise DataIntegrityError(
                f"ability supplement row {row_index}: in_grid must be a boolean",
                row_index=row_index,
                field="in_grid",
            )
        ability_id = _optional_text(payload, "ability", row_index=row_index)
        slot = _required_text(payload, "slot", row_index=row_index)
        charges_consumed = payload.get("charges_consumed")
        if type(charges_consumed) is not int or charges_consumed < 0:
            raise DataIntegrityError(
                f"ability supplement row {row_index}: charges_consumed must be a "
                "non-negative integer",
                row_index=row_index,
                field="charges_consumed",
            )
        quality = _required_text(payload, "quality", row_index=row_index)
        interpolated = payload.get("interpolated")
        if "interpolated" not in payload:
            raise DataIntegrityError(
                f"ability supplement row {row_index}: interpolated is required",
                row_index=row_index,
                field="interpolated",
            )
        vectors_supported = quality in {"ok", "missing_after", "missing_before"}
        if not vectors_supported or interpolated is None:
            position = aim = velocity = None
        elif isinstance(interpolated, Mapping):
            position = _vector(interpolated.get("position"), field="position", row_index=row_index)
            aim = _vector(interpolated.get("view"), field="view", row_index=row_index)
            velocity = _vector(interpolated.get("velocity"), field="velocity", row_index=row_index)
        else:
            raise DataIntegrityError(
                f"ability supplement row {row_index}: interpolated must be an object or null",
                row_index=row_index,
                field="interpolated",
            )
        try:
            yield AbilitySupplementEvidence(
                event_id=event_id,
                series_id=series_id,
                game_id=game_id,
                participant_id=participant_id,
                in_grid=in_grid,
                occurred_at=occurred_at,
                ability_id=ability_id,
                slot=slot,
                charges_consumed=charges_consumed,
                quality=quality,
                position=position,
                aim=aim,
                velocity=velocity,
                source_sha256=source_sha256,
            )
        except ValidationError as exc:
            raise DataIntegrityError(
                f"ability supplement row {row_index}: invalid ability evidence",
                row_index=row_index,
                field="ability_supplement",
            ) from exc
