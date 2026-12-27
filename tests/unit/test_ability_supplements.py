"""Boundary validation for streamed ability supplement rows (FR-31, FR-37)."""

import json
from pathlib import Path

import pytest
import zstandard

from src.adapter.ability_supplements import read_ability_supplements
from src.adapter.series_index import SeriesIndexEntry
from src.core.errors import DataIntegrityError


def _entry(root: Path) -> SeriesIndexEntry:
    return SeriesIndexEntry(
        series_id="SYNTH-SERIES-1",
        feed_path=Path("val/events_SYNTH-SERIES-1_grid.jsonl.zst"),
        ability_supplement_path=Path("val-ability-supplements/SYNTH-SERIES-1.jsonl.zst"),
        event="SYNTH-EVENT",
        stage="SYNTH-STAGE",
        scheduled_start=None,
        teams=None,
    )


def _write_record(root: Path, payload: dict[str, object]) -> None:
    folder = root / "val-ability-supplements"
    folder.mkdir(parents=True, exist_ok=True)
    compressed = zstandard.ZstdCompressor().compress((json.dumps(payload) + "\n").encode("utf-8"))
    (folder / "SYNTH-SERIES-1.jsonl.zst").write_bytes(compressed)


def _payload() -> dict[str, object]:
    return {
        "series_id": "SYNTH-SERIES-1",
        "game_id": "SYNTH-GAME-1",
        "grid_event_id": "SYNTH-EVENT-1",
        "in_grid": True,
        "occurred_at": "2026-01-01T00:00:00.000Z",
        "player_id": "SYNTH-PLAYER-1",
        "ability": "SYNTH-ABILITY-1",
        "slot": "SYNTH-SLOT",
        "charges_consumed": 1,
        "interpolated": {
            "position": {"x": 1, "y": 2, "z": 3},
            "view": {"x": 0, "y": 1, "z": 0},
            "velocity": {"x": 4, "y": 5, "z": 6},
        },
        "quality": "ok",
    }


def test_reader_streams_validated_rows_and_keeps_source_vectors(tmp_path: Path) -> None:
    _write_record(tmp_path, _payload())

    rows = tuple(read_ability_supplements(tmp_path, _entry(tmp_path)))

    assert len(rows) == 1
    assert rows[0].event_id == "SYNTH-EVENT-1"
    assert rows[0].position is not None
    assert rows[0].position.x == 1.0
    assert len(rows[0].source_sha256) == 64


def test_reader_rejects_series_identity_mismatch(tmp_path: Path) -> None:
    payload = _payload()
    payload["series_id"] = "SYNTH-OTHER-SERIES"
    _write_record(tmp_path, payload)

    with pytest.raises(DataIntegrityError, match="does not match the index"):
        tuple(read_ability_supplements(tmp_path, _entry(tmp_path)))


def test_reader_rejects_non_finite_vector_components(tmp_path: Path) -> None:
    payload = _payload()
    interpolated = payload["interpolated"]
    assert isinstance(interpolated, dict)
    position = interpolated["position"]
    assert isinstance(position, dict)
    position["x"] = float("inf")
    _write_record(tmp_path, payload)

    with pytest.raises(DataIntegrityError, match="non-finite"):
        tuple(read_ability_supplements(tmp_path, _entry(tmp_path)))


def test_reader_rejects_missing_required_values(tmp_path: Path) -> None:
    payload = _payload()
    payload.pop("slot")
    _write_record(tmp_path, payload)

    with pytest.raises(DataIntegrityError, match="slot"):
        tuple(read_ability_supplements(tmp_path, _entry(tmp_path)))
