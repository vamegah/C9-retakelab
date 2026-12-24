"""Structured JSON-lines logging to stdout and a rotating file (NFR-3)."""

import io
import json
import logging
import re
from pathlib import Path
from typing import Any

import pytest

from src.service.logging_config import (
    REDACTED,
    REQUIRED_KEYS,
    configure_logging,
    dataset_id_var,
    log_event,
    redact,
    request_id_var,
    shutdown_logging,
)

TS_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")


def _configure(tmp_path: Path, **overrides: Any) -> tuple[io.StringIO, Path]:
    stream = io.StringIO()
    options: dict[str, Any] = {
        "level": "INFO",
        "log_file": tmp_path / "log" / "retakelab.jsonl",
        "max_bytes": 1_048_576,
        "backup_count": 3,
        "stream": stream,
    }
    options.update(overrides)
    configure_logging(**options)
    return stream, options["log_file"]


def _lines(text: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in text.splitlines() if line]


def test_every_line_is_json_with_the_six_required_keys(tmp_path: Path) -> None:
    stream, _ = _configure(tmp_path)

    log_event(logging.getLogger("retakelab.test"), logging.INFO, "ingest_completed", rows=12)
    logging.getLogger("third.party").warning("plain %s message", "library")

    first, second = _lines(stream.getvalue())
    for line in (first, second):
        assert tuple(line)[: len(REQUIRED_KEYS)] == REQUIRED_KEYS
        assert TS_PATTERN.match(line["ts"])
    assert (first["level"], first["logger"], first["event"]) == (
        "INFO",
        "retakelab.test",
        "ingest_completed",
    )
    assert first["rows"] == 12
    assert (second["level"], second["event"]) == ("WARNING", "plain library message")
    assert second["request_id"] is None and second["dataset_id"] is None


def test_the_same_lines_go_to_stdout_and_to_the_log_file(tmp_path: Path) -> None:
    stream, log_file = _configure(tmp_path)

    log_event(logging.getLogger("retakelab.test"), logging.INFO, "one")
    log_event(logging.getLogger("retakelab.test"), logging.ERROR, "two")
    shutdown_logging()

    assert log_file.read_text(encoding="utf-8") == stream.getvalue()
    assert [line["event"] for line in _lines(stream.getvalue())] == ["one", "two"]


def test_stdout_is_the_default_stream(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(
        level="INFO", log_file=tmp_path / "retakelab.jsonl", max_bytes=4096, backup_count=1
    )

    log_event(logging.getLogger("retakelab.test"), logging.INFO, "to_stdout")

    captured = capsys.readouterr()
    assert [line["event"] for line in _lines(captured.out)] == ["to_stdout"]
    assert captured.err == ""


@pytest.mark.parametrize(
    ("level", "expected"),
    [
        ("DEBUG", ["debug", "info", "warning", "error"]),
        ("INFO", ["info", "warning", "error"]),
        ("WARNING", ["warning", "error"]),
        ("ERROR", ["error"]),
    ],
)
def test_level_is_configurable(tmp_path: Path, level: str, expected: list[str]) -> None:
    stream, _ = _configure(tmp_path, level=level)
    logger = logging.getLogger("retakelab.test")

    for name in ("debug", "info", "warning", "error"):
        log_event(logger, getattr(logging, name.upper()), name)

    assert [line["event"] for line in _lines(stream.getvalue())] == expected


def test_request_and_dataset_ids_come_from_the_context(tmp_path: Path) -> None:
    stream, _ = _configure(tmp_path)
    request_token = request_id_var.set("req-ctx")
    dataset_token = dataset_id_var.set("dataset-ctx")
    try:
        log_event(logging.getLogger("retakelab.test"), logging.INFO, "from_context")
        logging.getLogger("third.party").info("library line")
        log_event(
            logging.getLogger("retakelab.test"),
            logging.INFO,
            "explicit",
            request_id="req-explicit",
            dataset_id="dataset-explicit",
        )
    finally:
        request_id_var.reset(request_token)
        dataset_id_var.reset(dataset_token)

    from_context, library, explicit = _lines(stream.getvalue())
    assert (from_context["request_id"], from_context["dataset_id"]) == ("req-ctx", "dataset-ctx")
    assert (library["request_id"], library["dataset_id"]) == ("req-ctx", "dataset-ctx")
    assert (explicit["request_id"], explicit["dataset_id"]) == ("req-explicit", "dataset-explicit")


def test_extra_fields_cannot_overwrite_the_required_keys(tmp_path: Path) -> None:
    stream, _ = _configure(tmp_path)

    log_event(logging.getLogger("retakelab.test"), logging.INFO, "real_event", level="FAKE", ts="x")

    (line,) = _lines(stream.getvalue())
    assert line["level"] == "INFO" and line["event"] == "real_event"
    assert TS_PATTERN.match(line["ts"])


@pytest.mark.parametrize(
    "key",
    [
        "api_key",
        "grid_api_key",
        "password",
        "db_passwd",
        "access_token",
        "Authorization",
        "client_secret",
        "credentials",
    ],
)
def test_values_under_secret_looking_keys_are_redacted(tmp_path: Path, key: str) -> None:
    stream, log_file = _configure(tmp_path)

    log_event(
        logging.getLogger("retakelab.test"),
        logging.INFO,
        "config_loaded",
        **{key: "test-only-not-a-real-key"},
        nested={"inner": {key: "test-only-not-a-real-key"}, "port": 8000},
    )
    shutdown_logging()

    (line,) = _lines(stream.getvalue())
    assert line[key] == REDACTED
    assert line["nested"] == {"inner": {key: REDACTED}, "port": 8000}
    assert "test-only-not-a-real-key" not in stream.getvalue()
    assert "test-only-not-a-real-key" not in log_file.read_text(encoding="utf-8")


def test_redact_leaves_ordinary_values_unchanged() -> None:
    assert redact("row_count", 1200) == 1200
    assert redact("sha256", "a" * 64) == "a" * 64
    assert redact("paths", {"database": "var/retakelab.db"}) == {"database": "var/retakelab.db"}


def test_messages_with_newlines_quotes_and_non_ascii_stay_one_json_line(tmp_path: Path) -> None:
    stream, _ = _configure(tmp_path)
    message = 'line one\nline "two" – Ünïcode'

    logging.getLogger("retakelab.test").info(message)

    assert stream.getvalue().count("\n") == 1
    assert _lines(stream.getvalue())[0]["event"] == message


def test_values_that_are_not_json_types_are_rendered_as_text(tmp_path: Path) -> None:
    stream, _ = _configure(tmp_path)

    log_event(logging.getLogger("retakelab.test"), logging.INFO, "paths", path=Path("var") / "x")

    assert _lines(stream.getvalue())[0]["path"] == str(Path("var") / "x")


def test_exceptions_are_logged_with_their_traceback(tmp_path: Path) -> None:
    stream, _ = _configure(tmp_path)

    try:
        raise RuntimeError("boom")
    except RuntimeError:
        logging.getLogger("retakelab.test").exception("failed")

    (line,) = _lines(stream.getvalue())
    assert line["event"] == "failed" and line["level"] == "ERROR"
    assert "RuntimeError: boom" in line["exception"]


def test_log_file_rotates_by_size_and_keeps_the_configured_number_of_backups(
    tmp_path: Path,
) -> None:
    _, log_file = _configure(tmp_path, max_bytes=2048, backup_count=2)
    logger = logging.getLogger("retakelab.test")

    for index in range(200):
        log_event(logger, logging.INFO, "rotation_probe", index=index, padding="x" * 40)
    shutdown_logging()

    files = sorted(path.name for path in log_file.parent.iterdir())
    assert files == ["retakelab.jsonl", "retakelab.jsonl.1", "retakelab.jsonl.2"]
    for path in log_file.parent.iterdir():
        assert path.stat().st_size <= 2048
        assert all(set(REQUIRED_KEYS) <= set(line) for line in _lines(path.read_text("utf-8")))
    newest = _lines(log_file.read_text(encoding="utf-8"))
    assert newest[-1]["index"] == 199


def test_reconfiguring_replaces_handlers_instead_of_duplicating_lines(tmp_path: Path) -> None:
    first, _ = _configure(tmp_path)
    second, _ = _configure(tmp_path)

    log_event(logging.getLogger("retakelab.test"), logging.INFO, "once")

    assert first.getvalue() == ""
    assert len(_lines(second.getvalue())) == 1


def test_shutdown_releases_the_log_file(tmp_path: Path) -> None:
    stream, log_file = _configure(tmp_path)
    log_event(logging.getLogger("retakelab.test"), logging.INFO, "before_shutdown")

    shutdown_logging()
    log_event(logging.getLogger("retakelab.test"), logging.INFO, "after_shutdown")
    log_file.unlink()

    assert not log_file.exists()
    assert [line["event"] for line in _lines(stream.getvalue())] == ["before_shutdown"]
