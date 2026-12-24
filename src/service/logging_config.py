"""Structured JSON-lines logging to stdout and a rotating file (NFR-3).

Every line carries ``ts``, ``level``, ``logger``, ``event``, ``request_id`` and
``dataset_id``. Values under secret-looking keys are redacted, and no personal
data is logged by this application.
"""

import json
import logging
import re
import sys
from collections.abc import Mapping
from contextvars import ContextVar
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Final, TextIO

REDACTED: Final = "[REDACTED]"
REQUIRED_KEYS: Final = ("ts", "level", "logger", "event", "request_id", "dataset_id")

_SECRET_KEY: Final = re.compile(
    r"secret|password|passwd|token|api_key|apikey|authorization|credential", re.I
)
_HANDLER_MARK: Final = "_retakelab_handler"

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
dataset_id_var: ContextVar[str | None] = ContextVar("dataset_id", default=None)


def redact(key: str, value: Any) -> Any:
    if _SECRET_KEY.search(key):
        return REDACTED
    if isinstance(value, Mapping):
        return {str(name): redact(str(name), item) for name, item in value.items()}
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        timestamp = datetime.fromtimestamp(record.created, tz=timezone.utc)
        payload: dict[str, Any] = {
            "ts": timestamp.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
            "request_id": getattr(record, "request_id", None) or request_id_var.get(),
            "dataset_id": getattr(record, "dataset_id", None) or dataset_id_var.get(),
        }
        fields = getattr(record, "fields", None)
        if isinstance(fields, Mapping):
            for key, value in fields.items():
                if key not in payload:
                    payload[str(key)] = redact(str(key), value)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str, ensure_ascii=False)


def log_event(
    logger: logging.Logger,
    level: int,
    event: str,
    /,
    *,
    request_id: str | None = None,
    dataset_id: str | None = None,
    **fields: Any,
) -> None:
    """Log one structured event; explicit ids override the context values.

    The first three parameters are positional-only, so a field may be named
    ``level``, ``logger`` or ``event`` without raising. Such a field never
    replaces the required key of the same name.
    """
    logger.log(
        level,
        event,
        extra={"request_id": request_id, "dataset_id": dataset_id, "fields": fields},
    )


def shutdown_logging() -> None:
    """Remove and close the handlers installed by ``configure_logging``."""
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, _HANDLER_MARK, False):
            root.removeHandler(handler)
            handler.close()


def configure_logging(
    *,
    level: str,
    log_file: Path,
    max_bytes: int,
    backup_count: int,
    stream: TextIO | None = None,
) -> None:
    """Route all logging through JSON lines on stdout and a size-rotated file."""
    shutdown_logging()
    log_file.parent.mkdir(parents=True, exist_ok=True)
    formatter = JsonFormatter()
    handlers: list[logging.Handler] = [
        logging.StreamHandler(stream if stream is not None else sys.stdout),
        RotatingFileHandler(
            log_file, maxBytes=max_bytes, backupCount=backup_count, encoding="utf-8"
        ),
    ]
    root = logging.getLogger()
    for handler in handlers:
        handler.setFormatter(formatter)
        setattr(handler, _HANDLER_MARK, True)
        root.addHandler(handler)
    root.setLevel(level)
