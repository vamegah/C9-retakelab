"""FR-34 source-backed filter endpoint contract tests."""

import json
from pathlib import Path

import pytest

from src.core.filters import CompetitionSegment
from src.service.app import create_app
from src.service.ingest import ingest_dataset
from tests.helpers import call_app, make_settings, write_fixture


def _ready_settings(root: Path, *, stl_data_dir: Path | None = None):
    settings = make_settings(root, stl_data_dir=stl_data_dir)
    write_fixture(settings)
    ingest_dataset(settings)
    return settings


def _post_filter(app, filters: dict[str, str], **extra: object):
    payload: dict[str, object] = {"filters": filters, **extra}
    return call_app(
        app,
        (
            "POST",
            "/segments/filter",
            {"content-type": "application/json"},
            json.dumps(payload).encode("utf-8"),
        ),
    )[0]


def test_filter_endpoint_applies_source_filter_and_returns_full_availability(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from src.service import app as service_app

    segments = (
        CompetitionSegment(
            series_id="SYNTH-SERIES-1",
            competition_id="SYNTH-EVENT-1",
            competition_name="SYNTHETIC Event One",
            player_id="SYNTH-PLAYER-1",
        ),
        CompetitionSegment(
            series_id="SYNTH-SERIES-2",
            competition_id="SYNTH-EVENT-2",
            competition_name="SYNTHETIC Event Two",
            player_id="SYNTH-PLAYER-2",
        ),
    )
    monkeypatch.setattr(service_app, "load_competition_segments", lambda _: segments)
    settings = _ready_settings(tmp_path, stl_data_dir=tmp_path)
    app = create_app(settings)

    response = _post_filter(app, {"competition": "SYNTH-EVENT-2"})

    assert response.status == 200
    assert response.headers["x-request-id"]
    body = response.json()
    assert body["complete"] is True
    assert body["requested_dimensions"] == ["competition"]
    assert body["applied_dimensions"] == ["competition"]
    assert [segment["series_id"] for segment in body["segments"]] == ["SYNTH-SERIES-2"]
    assert body["segments"][0]["competition_name"] == "SYNTHETIC Event Two"
    availability = {item["dimension"]: item for item in body["dimension_availability"]}
    assert availability["region"]["state"] == "unavailable"
    assert availability["season"]["state"] == "unavailable"


def test_filter_endpoint_does_not_return_unfiltered_segments_for_unavailable_only_query(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from src.service import app as service_app

    segments = (CompetitionSegment(series_id="SYNTH-SERIES-1"),)
    monkeypatch.setattr(service_app, "load_competition_segments", lambda _: segments)
    settings = _ready_settings(tmp_path, stl_data_dir=tmp_path)

    response = _post_filter(create_app(settings), {"region": "SYNTH-REGION"})

    assert response.status == 200
    body = response.json()
    assert body["complete"] is False
    assert body["applied_dimensions"] == []
    assert body["segments"] == []
    assert body["dimension_availability"][2]["state"] == "unavailable"


def test_filter_endpoint_requires_configured_external_source(tmp_path: Path) -> None:
    settings = _ready_settings(tmp_path)

    response = _post_filter(create_app(settings), {"series": "SYNTH-SERIES-1"})

    assert response.status == 500
    assert response.json()["code"] == "C9-CONFIG-005"
    assert response.json()["request_id"] == response.headers["x-request-id"]


def test_filter_endpoint_rejects_extra_request_fields(tmp_path: Path) -> None:
    settings = _ready_settings(tmp_path, stl_data_dir=tmp_path)

    response = _post_filter(create_app(settings), {"series": "SYNTH-SERIES-1"}, unexpected=True)

    assert response.status == 422
    assert response.json()["code"] == "C9-VALIDATION-007"
    assert set(response.json()) == {"code", "message", "request_id", "remediation"}


def test_filter_endpoint_requires_at_least_one_filter(tmp_path: Path) -> None:
    settings = _ready_settings(tmp_path, stl_data_dir=tmp_path)

    response = _post_filter(create_app(settings), {})

    assert response.status == 422
    assert response.json()["code"] == "C9-VALIDATION-007"
