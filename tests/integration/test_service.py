"""Foundation readiness, error envelopes, and request tracing (NFR-3, NFR-5, FR-16)."""

import io
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from src.service.app import create_app
from src.service.config import Settings
from src.service.ingest import ingest_dataset
from src.service.logging_config import (
    configure_logging,
    dataset_id_var,
    shutdown_logging,
)
from src.service.readiness import evaluate_readiness
from tests.helpers import call_app, make_settings, write_fixture


def _ready_settings(tmp_path: Path) -> Settings:
    settings = make_settings(tmp_path)
    write_fixture(settings)
    ingest_dataset(settings)
    return settings


def test_ingest_and_readiness_restore_the_callers_dataset_log_context(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    write_fixture(settings)
    original_dataset_id = dataset_id_var.get()

    ingest_dataset(settings)
    assert dataset_id_var.get() == original_dataset_id

    readiness = evaluate_readiness(settings)
    assert readiness.ready
    assert dataset_id_var.get() == original_dataset_id


def test_readyz_verifies_dataset_and_exposes_only_the_foundation_route(tmp_path: Path) -> None:
    settings = _ready_settings(tmp_path)
    app = create_app(settings)

    assert {route.path for route in app.routes} == {"/readyz", "/segments/filter"}

    (response,) = call_app(app, ("GET", "/readyz"))

    assert response.status == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["dataset_id"] == settings.dataset_id
    assert body["synthetic"] is True
    assert body["checks"] == {
        "config": "ok",
        "migrations": "ok",
        "dataset": "ok",
        "model": "not_implemented",
    }
    assert "dataset_sha256" in body and "schema_version" in body
    assert "x-request-id" in response.headers


def test_readyz_refuses_a_corrupted_dataset_with_data_error_envelope(tmp_path: Path) -> None:
    settings = _ready_settings(tmp_path)
    with closing(sqlite3.connect(settings.database_path)) as connection:
        connection.execute(
            "UPDATE rounds SET retake_won = 1 - retake_won WHERE round_id = ?",
            ("T-S01-R03",),
        )
        connection.commit()

    (response,) = call_app(create_app(settings), ("GET", "/readyz"))

    assert response.status == 503
    body = response.json()
    assert body["code"] == "C9-DATA-001"
    assert body["message"]
    assert body["remediation"]
    assert body["request_id"] == response.headers["x-request-id"]


def test_http_errors_use_standard_statuses_and_the_four_field_envelope(tmp_path: Path) -> None:
    settings = _ready_settings(tmp_path)
    not_found, method_not_allowed = call_app(
        create_app(settings), ("GET", "/unknown"), ("POST", "/readyz")
    )

    assert not_found.status == 404
    assert not_found.json()["code"] == "C9-NOTFOUND-006"
    assert method_not_allowed.status == 405
    assert method_not_allowed.json()["code"] == "C9-VALIDATION-007"
    for response in (not_found, method_not_allowed):
        body = response.json()
        assert set(body) == {"code", "message", "request_id", "remediation"}
        assert body["request_id"] == response.headers["x-request-id"]


def test_request_id_is_server_generated_and_included_in_request_log(
    tmp_path: Path,
) -> None:
    settings = _ready_settings(tmp_path)
    stream = io.StringIO()
    configure_logging(
        level="INFO",
        log_file=tmp_path / "logs" / "service.jsonl",
        max_bytes=4096,
        backup_count=1,
        stream=stream,
    )
    try:
        (response,) = call_app(
            create_app(settings),
            ("GET", "/readyz", {"X-Request-Id": "client-supplied"}),
        )
    finally:
        shutdown_logging()

    request_id = response.headers["x-request-id"]
    assert request_id != "client-supplied"
    assert response.status == 200
    request_logs = [json.loads(line) for line in stream.getvalue().splitlines()]
    completed = next(log for log in request_logs if log["event"] == "request_completed")
    assert completed["request_id"] == request_id
    assert completed["dataset_id"] == settings.dataset_id
