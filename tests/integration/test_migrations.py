"""Versioned, idempotent migrations and the Foundation schema (NFR-7, FR-4)."""

import shutil
import sqlite3
from pathlib import Path

import pytest

from src.adapter.database import connect, transaction
from src.adapter.migrations import (
    applied_migrations,
    apply_migrations,
    discover_migrations,
    split_statements,
)
from src.core.errors import ConfigError, DataIntegrityError
from tests.helpers import FIXED_NOW, MIGRATIONS_DIR, fixed_now

FR4_TABLES = {"rounds", "buy_records", "dataset_registry", "audit_log", "schema_migrations"}
GRID_TABLES = {"grid_series_registry", "grid_game_sessions"}


def _tables(connection: sqlite3.Connection) -> set[str]:
    rows = connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall()
    return {str(row[0]) for row in rows}


def _copy_migrations(tmp_path: Path) -> Path:
    target = tmp_path / "migrations"
    shutil.copytree(MIGRATIONS_DIR, target)
    return target


def test_initial_migration_creates_the_five_fr4_tables(connection: sqlite3.Connection) -> None:
    assert FR4_TABLES <= _tables(connection)


def test_grid_migration_creates_the_registry_and_session_tables(
    connection: sqlite3.Connection,
) -> None:
    assert GRID_TABLES <= _tables(connection)


def test_applied_migration_is_recorded_in_schema_migrations(
    connection: sqlite3.Connection,
) -> None:
    rows = connection.execute(
        "SELECT version, name, sha256, applied_at FROM schema_migrations"
    ).fetchall()
    migrations = discover_migrations(MIGRATIONS_DIR)

    assert rows == [
        (migration.version, migration.name, migration.sha256, FIXED_NOW) for migration in migrations
    ]
    assert applied_migrations(connection) == {
        migration.version: migration.sha256 for migration in migrations
    }


def test_first_run_reports_the_versions_it_applied(tmp_path: Path) -> None:
    database = connect(tmp_path / "new.db")
    try:
        assert applied_migrations(database) == {}
        assert apply_migrations(database, MIGRATIONS_DIR, now=fixed_now) == ["0001", "0002"]
    finally:
        database.close()


def test_reapplying_migrations_is_a_no_op(connection: sqlite3.Connection) -> None:
    schema_before = connection.execute("SELECT sql FROM sqlite_master ORDER BY name").fetchall()

    assert apply_migrations(connection, MIGRATIONS_DIR, now=fixed_now) == []
    assert apply_migrations(connection, MIGRATIONS_DIR, now=fixed_now) == []

    assert connection.execute("SELECT COUNT(*) FROM schema_migrations").fetchone() == (2,)
    assert connection.execute("SELECT sql FROM sqlite_master ORDER BY name").fetchall() == (
        schema_before
    )


def test_restart_on_an_existing_database_file_keeps_the_data(tmp_path: Path) -> None:
    path = tmp_path / "restart.db"
    first = connect(path)
    try:
        apply_migrations(first, MIGRATIONS_DIR, now=fixed_now)
        first.execute(
            "INSERT INTO dataset_registry VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("kept", "1.0.0", "a" * 64, 0, 1, FIXED_NOW, "SYNTHETIC test row"),
        )
    finally:
        first.close()

    second = connect(path)
    try:
        assert apply_migrations(second, MIGRATIONS_DIR, now=fixed_now) == []
        assert second.execute("SELECT dataset_id FROM dataset_registry").fetchall() == [("kept",)]
    finally:
        second.close()


def test_failed_migration_is_rolled_back_completely(tmp_path: Path) -> None:
    migrations = _copy_migrations(tmp_path)
    (migrations / "0003_broken.sql").write_text(
        "CREATE TABLE half_applied (id INTEGER PRIMARY KEY);\n"
        "INSERT INTO table_that_does_not_exist VALUES (1);\n",
        encoding="utf-8",
    )
    database = connect(tmp_path / "rollback.db")
    try:
        with pytest.raises(ConfigError, match="0003_broken failed and was rolled back"):
            apply_migrations(database, migrations, now=fixed_now)

        assert FR4_TABLES | GRID_TABLES <= _tables(database)
        assert applied_migrations(database).keys() == {"0001", "0002"}
        assert not database.in_transaction
    finally:
        database.close()


def test_pending_migration_is_applied_once_in_version_order(tmp_path: Path) -> None:
    migrations = _copy_migrations(tmp_path)
    database = connect(tmp_path / "upgrade.db")
    try:
        apply_migrations(database, migrations, now=fixed_now)
        (migrations / "0003_add_note.sql").write_text(
            "CREATE TABLE note (id INTEGER PRIMARY KEY);\n", encoding="utf-8"
        )

        assert apply_migrations(database, migrations, now=fixed_now) == ["0003"]
        assert apply_migrations(database, migrations, now=fixed_now) == []
        assert "note" in _tables(database)
        assert list(applied_migrations(database)) == ["0001", "0002", "0003"]
    finally:
        database.close()


def test_edit_to_an_applied_migration_is_detected(tmp_path: Path) -> None:
    migrations = _copy_migrations(tmp_path)
    database = connect(tmp_path / "edited.db")
    try:
        apply_migrations(database, migrations, now=fixed_now)
        with open(migrations / "0001_init.sql", "a", encoding="utf-8") as handle:
            handle.write("CREATE TABLE sneaked_in (id INTEGER);\n")

        with pytest.raises(DataIntegrityError, match="changed after it was applied") as caught:
            apply_migrations(database, migrations, now=fixed_now)

        assert caught.value.field == "sha256"
        assert "sneaked_in" not in _tables(database)
    finally:
        database.close()


def test_database_newer_than_the_build_is_refused(tmp_path: Path) -> None:
    database = connect(tmp_path / "newer.db")
    try:
        apply_migrations(database, MIGRATIONS_DIR, now=fixed_now)
        database.execute(
            "INSERT INTO schema_migrations VALUES (?, ?, ?, ?)",
            ("0099", "from_the_future", "b" * 64, FIXED_NOW),
        )

        with pytest.raises(DataIntegrityError, match="version 0099") as caught:
            apply_migrations(database, MIGRATIONS_DIR, now=fixed_now)

        assert "docs/operations.md" in caught.value.remediation
    finally:
        database.close()


def test_migration_checksum_ignores_line_ending_style(tmp_path: Path) -> None:
    migrations = tmp_path / "crlf"
    migrations.mkdir()
    sql = (MIGRATIONS_DIR / "0001_init.sql").read_text(encoding="utf-8").replace("\r\n", "\n")
    (migrations / "0001_init.sql").write_bytes(sql.replace("\n", "\r\n").encode("utf-8"))

    assert (
        discover_migrations(migrations)[0].sha256 == discover_migrations(MIGRATIONS_DIR)[0].sha256
    )


@pytest.mark.parametrize("name", ["1_init.sql", "0002-Bad.sql", "0002_Upper.sql", "notes.sql"])
def test_badly_named_migration_file_is_a_config_error(tmp_path: Path, name: str) -> None:
    migrations = _copy_migrations(tmp_path)
    (migrations / name).write_text("SELECT 1;\n", encoding="utf-8")

    with pytest.raises(ConfigError, match="is not named NNNN_lower_snake_case.sql"):
        discover_migrations(migrations)


def test_two_files_with_the_same_version_are_a_config_error(tmp_path: Path) -> None:
    migrations = _copy_migrations(tmp_path)
    (migrations / "0001_again.sql").write_text("SELECT 1;\n", encoding="utf-8")

    with pytest.raises(ConfigError, match="version 0001 is defined more than once"):
        discover_migrations(migrations)


def test_migration_applied_by_another_process_first_is_not_applied_twice(
    connection: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two processes start together: this one read an empty state before the other committed."""
    real = applied_migrations
    calls = 0

    def stale_then_real(database: sqlite3.Connection) -> dict[str, str]:
        nonlocal calls
        calls += 1
        return {} if calls == 1 else real(database)

    monkeypatch.setattr("src.adapter.migrations.applied_migrations", stale_then_real)

    assert apply_migrations(connection, MIGRATIONS_DIR, now=fixed_now) == []
    assert calls == 3
    assert connection.execute("SELECT COUNT(*) FROM schema_migrations").fetchone() == (2,)
    assert not connection.in_transaction


def test_missing_or_empty_migrations_directory_is_a_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="is not a directory"):
        discover_migrations(tmp_path / "absent")

    (tmp_path / "empty").mkdir()
    with pytest.raises(ConfigError, match="contains no migration files"):
        discover_migrations(tmp_path / "empty")


def test_split_statements_keeps_trigger_bodies_whole() -> None:
    statements = split_statements((MIGRATIONS_DIR / "0001_init.sql").read_text(encoding="utf-8"))

    assert len(statements) == 7
    assert [statement.split()[1] for statement in statements] == ["TABLE"] * 5 + ["TRIGGER"] * 2
    assert all(statement.rstrip().endswith(";") for statement in statements)
    assert "RAISE(ABORT, 'audit_log is append-only')" in statements[-1]


def test_split_statements_rejects_an_unterminated_statement() -> None:
    with pytest.raises(ConfigError, match="incomplete SQL statement"):
        split_statements("CREATE TABLE a (id INTEGER);\nCREATE TABLE b (id INTEGER")


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE audit_log SET outcome = 'rewritten'",
        "DELETE FROM audit_log",
    ],
)
def test_audit_log_rejects_update_and_delete(
    connection: sqlite3.Connection, statement: str
) -> None:
    connection.execute(
        "INSERT INTO audit_log (ts, actor, action, target, outcome, prev_hash, hash) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (FIXED_NOW, "cli", "dataset_ingest", "dataset:x", "ingested", "0" * 64, "c" * 64),
    )

    with pytest.raises(sqlite3.IntegrityError, match="audit_log is append-only"):
        connection.execute(statement)

    assert connection.execute("SELECT outcome FROM audit_log").fetchall() == [("ingested",)]


def test_schema_rejects_out_of_contract_rows(connection: sqlite3.Connection) -> None:
    connection.execute(
        "INSERT INTO dataset_registry VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("d", "1.0.0", "a" * 64, 1, 1, FIXED_NOW, "SYNTHETIC test row"),
    )
    insert_round = (
        "INSERT INTO rounds VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
        "?, ?)"
    )
    valid = ["d", "r1", "s1", 1, "opp", "Ascent", "A", 1, 40.0, 70.0, 3, 3, 1, 1, 1, 0, 0, 0]
    valid += [None, None, None, 1, 1]
    connection.execute(insert_round, valid)

    def changed(position: int, value: object) -> list[object]:
        row: list[object] = list(valid)
        row[1] = "r2"
        row[3] = 2
        row[position] = value
        return row

    for position, value in (
        (6, "D"),  # site
        (10, 6),  # attackers_alive_at_plant
        (11, 0),  # defenders_alive_at_plant
        (12, 4),  # defuse_kits above defenders_alive_at_plant
        (14, 5),  # utility_flash
        (19, 0.5),  # plant_x without plant_y
        (0, "unregistered"),  # dataset_id without a registry row
    ):
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(insert_round, changed(position, value))

    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        duplicate_position: list[object] = list(valid)
        duplicate_position[1] = "r2"
        connection.execute(insert_round, duplicate_position)
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        connection.execute(
            "INSERT INTO buy_records VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("d", "no-such-round", 0, 0, 0, 0, 0, 0),
        )
    assert connection.execute("SELECT COUNT(*) FROM rounds").fetchone() == (1,)


def test_transaction_rolls_back_on_error_and_commits_on_success(
    connection: sqlite3.Connection,
) -> None:
    insert = "INSERT INTO dataset_registry VALUES (?, ?, ?, ?, ?, ?, ?)"
    row = ("tx", "1.0.0", "a" * 64, 0, 1, FIXED_NOW, "SYNTHETIC test row")

    with pytest.raises(RuntimeError, match="stop"):
        with transaction(connection):
            connection.execute(insert, row)
            raise RuntimeError("stop")
    assert connection.execute("SELECT COUNT(*) FROM dataset_registry").fetchone() == (0,)
    assert not connection.in_transaction

    with transaction(connection):
        connection.execute(insert, row)
    assert connection.execute("SELECT COUNT(*) FROM dataset_registry").fetchone() == (1,)
