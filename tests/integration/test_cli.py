"""Foundation CLI dispatch and local serve smoke coverage (FR-3, FR-4)."""

import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path
from urllib.request import urlopen

import pytest

from scripts.generate_synthetic_fixture import DEFAULT_OUTPUT
from src.adapter.registry import DatasetRegistry
from src.cli import EXIT_CONFIG, EXIT_OK, main
from src.service.config import Settings
from src.service.ingest import ingest_dataset
from tests.helpers import REPO_ROOT, make_settings, write_fixture


def _write_config(path: Path, settings: Settings) -> Path:
    config = {
        "source": "fixture",
        "dataset_id": settings.dataset_id,
        "fixture_path": str(settings.fixture_path),
        "registry_path": str(settings.registry_path),
        "database_path": str(settings.database_path),
        "migrations_dir": str(settings.migrations_dir),
        "log_file": str(settings.log_file),
    }
    path.write_text(json.dumps(config), encoding="utf-8", newline="\n")
    return path


def test_ingest_cli_is_idempotent(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    settings = make_settings(tmp_path)
    write_fixture(settings)
    config = _write_config(tmp_path / "app.json", settings)

    arguments = ["ingest", "--config", str(config), "--dataset-id", settings.dataset_id]
    assert main(arguments) == EXIT_OK
    with closing(sqlite3.connect(settings.database_path)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM audit_log").fetchone() == (1,)

    assert main(arguments) == EXIT_OK
    with closing(sqlite3.connect(settings.database_path)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM audit_log").fetchone() == (1,)
    assert "Traceback" not in capsys.readouterr().err


def test_generated_fixture_is_ingested_and_registered_idempotently(tmp_path: Path) -> None:
    settings = make_settings(
        tmp_path,
        dataset_id="retakelab-synthetic-v1",
        fixture_path=str(DEFAULT_OUTPUT),
    )
    config = _write_config(tmp_path / "app.json", settings)
    arguments = ["ingest", "--config", str(config), "--dataset-id", settings.dataset_id]

    assert main(arguments) == EXIT_OK
    registered = DatasetRegistry(settings.registry_path).get(settings.dataset_id)
    assert registered.synthetic is True
    assert registered.row_count == 1200

    assert main(arguments) == EXIT_OK
    with closing(sqlite3.connect(settings.database_path)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM rounds").fetchone() == (1200,)
        assert connection.execute("SELECT COUNT(*) FROM audit_log").fetchone() == (1,)


def test_invalid_cli_configuration_returns_a_clear_nonzero_exit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "invalid.json"
    config.write_text('{"port": 70000}', encoding="utf-8")

    assert main(["ingest", "--config", str(config)]) == EXIT_CONFIG

    error_output = capsys.readouterr().err
    assert "port:" in error_output
    assert "Traceback" not in error_output


def test_serve_cli_starts_and_serves_readyz_on_localhost(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    write_fixture(settings)
    ingest_dataset(settings)
    config = _write_config(tmp_path / "app.json", settings)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]

    environment = os.environ.copy()
    for name in tuple(environment):
        if name.upper().startswith("C9_"):
            del environment[name]
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "src.cli",
            "serve",
            "--config",
            str(config),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=REPO_ROOT,
        env=environment,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    output = ""
    try:
        deadline = time.monotonic() + 10
        response_body: bytes | None = None
        while time.monotonic() < deadline:
            if process.poll() is not None:
                break
            try:
                with urlopen(f"http://127.0.0.1:{port}/readyz", timeout=0.5) as response:
                    assert response.status == 200
                    response_body = response.read()
                    break
            except OSError:
                time.sleep(0.05)
    finally:
        if process.poll() is None:
            process.terminate()
        try:
            output, _ = process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            output, _ = process.communicate(timeout=5)

    if response_body is None:
        pytest.fail(f"serve did not return /readyz 200; process output: {output}")
    body = json.loads(response_body.decode("utf-8"))
    assert body["dataset_id"] == settings.dataset_id
    assert body["synthetic"] is True
