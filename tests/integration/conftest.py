"""Fixtures shared by the integration tests. Everything lives under ``tmp_path``."""

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from src.adapter.database import connect
from src.adapter.migrations import apply_migrations
from tests.helpers import MIGRATIONS_DIR, fixed_now


@pytest.fixture
def connection(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    """A migrated SQLite database that is always closed, as Windows requires."""
    database = connect(tmp_path / "db" / "retakelab.db")
    try:
        apply_migrations(database, MIGRATIONS_DIR, now=fixed_now)
        yield database
    finally:
        database.close()
