"""Versioned, idempotent SQL migration runner (NFR-7, FR-4).

Each ``NNNN_name.sql`` file is applied once, in version order, inside one
transaction together with its ``schema_migrations`` row. A failed migration
leaves the database unchanged. The file checksum is recorded so that an
edit to an already applied migration is detected instead of ignored.
"""

import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from src.adapter.database import transaction
from src.core.errors import ConfigError, DataIntegrityError
from src.core.hashing import sha256_hex

MIGRATION_FILE: Final = re.compile(r"^(?P<version>[0-9]{4})_(?P<name>[a-z0-9_]+)\.sql$")


@dataclass(frozen=True)
class Migration:
    version: str
    name: str
    sql: str
    sha256: str


def discover_migrations(migrations_dir: Path) -> list[Migration]:
    if not migrations_dir.is_dir():
        raise ConfigError(f"migrations_dir: {migrations_dir} is not a directory")
    migrations: dict[str, Migration] = {}
    for path in sorted(migrations_dir.glob("*.sql")):
        match = MIGRATION_FILE.match(path.name)
        if match is None:
            raise ConfigError(f"migrations_dir: {path.name} is not named NNNN_lower_snake_case.sql")
        version = match["version"]
        if version in migrations:
            raise ConfigError(f"migrations_dir: version {version} is defined more than once")
        sql = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        migrations[version] = Migration(
            version=version,
            name=match["name"],
            sql=sql,
            sha256=sha256_hex(sql.encode("utf-8")),
        )
    if not migrations:
        raise ConfigError(f"migrations_dir: {migrations_dir} contains no migration files")
    return [migrations[version] for version in sorted(migrations)]


def split_statements(sql: str) -> list[str]:
    """Split a script into complete statements, keeping trigger bodies intact."""
    statements: list[str] = []
    buffer = ""
    for line in sql.splitlines():
        if not buffer and (not line.strip() or line.lstrip().startswith("--")):
            continue
        buffer += line + "\n"
        if sqlite3.complete_statement(buffer):
            statements.append(buffer.strip())
            buffer = ""
    if buffer.strip():
        raise ConfigError("migration ends with an incomplete SQL statement")
    return statements


def applied_migrations(connection: sqlite3.Connection) -> dict[str, str]:
    """Return ``{version: sha256}`` for applied migrations; empty for a new database."""
    exists = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", ("schema_migrations",)
    ).fetchone()
    if exists is None:
        return {}
    rows = connection.execute("SELECT version, sha256 FROM schema_migrations").fetchall()
    return {str(version): str(checksum) for version, checksum in rows}


def apply_migrations(
    connection: sqlite3.Connection, migrations_dir: Path, *, now: Callable[[], str]
) -> list[str]:
    """Apply every pending migration and return the versions applied by this call."""
    migrations = discover_migrations(migrations_dir)
    applied = applied_migrations(connection)
    known = {migration.version for migration in migrations}
    unknown = sorted(set(applied) - known)
    if unknown:
        raise DataIntegrityError(
            f"schema_migrations: database has version {unknown[0]} that this build does not "
            "provide",
            field="version",
            remediation="Run a build that includes this migration, or follow the downgrade "
            "path in docs/operations.md.",
        )
    newly_applied: list[str] = []
    for migration in migrations:
        recorded = applied.get(migration.version)
        if recorded is not None:
            if recorded != migration.sha256:
                raise DataIntegrityError(
                    f"schema_migrations: migration {migration.version}_{migration.name} "
                    "changed after it was applied",
                    field="sha256",
                    remediation="Restore the original migration file and add changes as a "
                    "new numbered migration.",
                )
            continue
        statements = split_statements(migration.sql)
        try:
            with transaction(connection):
                if migration.version in applied_migrations(connection):
                    continue  # another process applied it while this one waited for the lock
                for statement in statements:
                    connection.execute(statement)
                connection.execute(
                    "INSERT INTO schema_migrations (version, name, sha256, applied_at) "
                    "VALUES (?, ?, ?, ?)",
                    (migration.version, migration.name, migration.sha256, now()),
                )
        except sqlite3.Error as exc:
            raise ConfigError(
                f"migrations_dir: migration {migration.version}_{migration.name} failed and "
                f"was rolled back: {exc}"
            ) from exc
        newly_applied.append(migration.version)
    return newly_applied
