"""Shared service wiring: the clock, audit actors, and a migrated database session."""

import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Final

from src.adapter.database import connect
from src.adapter.migrations import apply_migrations
from src.core.errors import ConfigError
from src.service.config import Settings

Clock = Callable[[], str]

ACTOR_CLI: Final = "cli"
ACTOR_SERVICE: Final = "service"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def database_session(settings: Settings, *, now: Clock = utc_now) -> Iterator[sqlite3.Connection]:
    """Open the configured database, apply pending migrations, and always close it."""
    try:
        connection = connect(settings.database_path)
    except (sqlite3.Error, OSError) as exc:
        raise ConfigError(f"database_path: cannot open {settings.database_path}: {exc}") from exc
    try:
        apply_migrations(connection, settings.migrations_dir, now=now)
        yield connection
    finally:
        connection.close()
