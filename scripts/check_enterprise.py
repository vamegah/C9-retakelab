#!/usr/bin/env python3
"""Run offline Foundation checks without asserting later-phase acceptance."""

import argparse
import ast
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from typing import Final

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.adapter.fixture import read_fixture  # noqa: E402
from src.adapter.migrations import apply_migrations  # noqa: E402
from src.adapter.registry import DatasetRegistry  # noqa: E402

REQUIRED_FOUNDATION_PATHS: Final = (
    ".env.example",
    "config/app.yaml",
    "migrations/0001_init.sql",
    "migrations/0002_grid_series_registry.sql",
    "data/parameters.json",
    "data/fixtures/rounds_sample.json",
    "data/registry.json",
    "DEPENDENCIES.md",
    "requirements.in",
    "requirements.txt",
    "requirements-dev.in",
    "requirements-dev.txt",
    "pyproject.toml",
    "Makefile",
    ".github/workflows/ci.yml",
    "scripts/check_enterprise.py",
    "scripts/generate_synthetic_fixture.py",
    "src/core/errors.py",
    "src/core/hashing.py",
    "src/core/records.py",
    "src/core/datasets.py",
    "src/core/audit.py",
    "src/core/eligibility.py",
    "src/adapter/migrations.py",
    "src/adapter/registry.py",
    "src/adapter/grid_registry.py",
    "src/adapter/series_index.py",
    "src/adapter/metadata.py",
    "src/adapter/streaming.py",
    "src/adapter/store.py",
    "src/adapter/fixture.py",
    "src/adapter/grid.py",
    "src/service/config.py",
    "src/service/logging_config.py",
    "src/service/readiness.py",
    "src/service/app.py",
    "src/service/ingest.py",
    "src/service/grid_ingest.py",
    "src/cli.py",
    "tests/unit/test_enterprise_check.py",
    "tests/unit/test_config.py",
    "tests/unit/test_logging.py",
    "tests/unit/test_errors.py",
    "tests/unit/test_records.py",
    "tests/unit/test_datasets.py",
    "tests/unit/test_audit_chain.py",
    "tests/unit/test_eligibility.py",
    "tests/unit/test_series_index.py",
    "tests/unit/test_metadata.py",
    "tests/unit/test_streaming.py",
    "tests/unit/test_synthetic_fixture.py",
    "tests/integration/test_migrations.py",
    "tests/integration/test_grid_registry.py",
    "tests/integration/test_grid_ingest.py",
    "tests/integration/test_adapters.py",
    "tests/integration/test_series_discovery.py",
    "tests/integration/test_source_metadata.py",
    "tests/integration/test_source_streaming.py",
    "tests/integration/test_registry.py",
    "tests/integration/test_store.py",
    "tests/integration/test_service.py",
    "tests/integration/test_cli.py",
)

PENDING_LATER_PHASE_CHECKS: Final = (
    "NFR-4 full liveness, metrics, and model readiness",
    "NFR-8 load and resource budgets",
    "NFR-11 and FR-25 accessibility evidence",
    "NFR-12 and FR-27 localization (EXT)",
    "NFR-13 packaging and offline bundle",
    "NFR-14 exported artifact provenance",
    "NFR-15 remaining contract, golden-file, and load-test gates",
    "NFR-17 release workflow and artifact publication",
    "NFR-18 full requirement documentation and demo evidence",
    "NFR-19 model/export/session audit coverage",
    "NFR-20 backup and restore (EXT)",
    "NFR-21 missing-model UI degradation",
    "NFR-22 complete dependency, license, and third-party notice evidence",
    "NFR-23 versioning and changelog (EXT)",
    "NFR-24 AI actor/reviewer audit semantics",
    "FR-5 through FR-27 analytics, API, artifact, and UI functionality",
    "FR-1/FR-28–FR-31 end-to-end GRID adapter, registry, and CLI acceptance",
    "FR-32–FR-41 reconstruction, analytics, coaching, benchmarking, and exploration",
)


def _module_string(tree: ast.Module, name: str) -> str | None:
    for node in tree.body:
        value: ast.expr | None = None
        target: ast.expr | None = None
        if isinstance(node, ast.AnnAssign):
            value, target = node.value, node.target
        elif isinstance(node, ast.Assign) and len(node.targets) == 1:
            value, target = node.value, node.targets[0]
        if isinstance(target, ast.Name) and target.id == name and value is not None:
            try:
                result = ast.literal_eval(value)
            except (TypeError, ValueError):
                return None
            return result if isinstance(result, str) else None
    return None


def check_required_paths(root: Path) -> list[str]:
    missing = [path for path in REQUIRED_FOUNDATION_PATHS if not (root / path).is_file()]
    return [f"missing Foundation file: {path}" for path in missing]


def check_environment_documentation(root: Path) -> list[str]:
    settings_path = root / "src" / "service" / "config.py"
    env_path = root / ".env.example"
    try:
        tree = ast.parse(settings_path.read_text(encoding="utf-8"))
        env_text = env_path.read_text(encoding="utf-8")
    except (OSError, SyntaxError, UnicodeError) as exc:
        return [f"NFR-1/NFR-2 environment check cannot read its inputs: {exc}"]

    settings_class = next(
        (node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "Settings"),
        None,
    )
    if settings_class is None:
        return ["NFR-1/NFR-2 environment check cannot find Settings in config.py"]
    fields = {
        node.target.id
        for node in settings_class.body
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
    }
    prefix = _module_string(tree, "ENV_PREFIX")
    config_file_env = _module_string(tree, "CONFIG_FILE_ENV")
    stl_data_dir_env = _module_string(tree, "STL_DATA_DIR_ENV")
    if not fields or prefix is None or config_file_env is None or stl_data_dir_env is None:
        return ["NFR-1/NFR-2 environment check cannot derive the Settings environment contract"]

    expected = {f"{prefix}{field.upper()}" for field in fields if field != "stl_data_dir"} | {
        config_file_env,
        stl_data_dir_env,
    }
    documented = re.findall(r"(?m)^\s*([A-Z][A-Z0-9_]*)\s*=", env_text)
    documented_set = set(documented)
    errors = []
    if len(documented) != len(documented_set):
        errors.append("NFR-2 .env.example contains duplicate environment keys")
    for key in sorted(expected - documented_set):
        errors.append(f"NFR-1/NFR-2 .env.example is missing {key}")
    for key in sorted(documented_set - expected):
        errors.append(f"NFR-1/NFR-2 .env.example documents unknown key {key}")
    return errors


def check_migrations(root: Path) -> list[str]:
    try:
        with closing(sqlite3.connect(":memory:")) as connection:
            first = apply_migrations(
                connection,
                root / "migrations",
                now=lambda: "2026-12-23T00:00:00Z",
            )
            second = apply_migrations(
                connection,
                root / "migrations",
                now=lambda: "2026-12-23T00:00:00Z",
            )
            tables = {
                str(row[0])
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = ?", ("table",)
                )
            }
    except Exception as exc:
        return [f"NFR-7 migration smoke check failed: {exc}"]

    required_tables = {
        "schema_migrations",
        "rounds",
        "buy_records",
        "dataset_registry",
        "audit_log",
        "grid_series_registry",
        "grid_game_sessions",
    }
    missing = sorted(required_tables - tables)
    errors = []
    if not first or first[0] != "0001":
        errors.append(f"NFR-7 expected the initial migration first; applied {first!r}")
    if "0002" not in first:
        errors.append("NFR-7 expected the approved GRID registry migration 0002")
    if second:
        errors.append(f"NFR-7 migration reapplication was not idempotent: {second!r}")
    if missing:
        errors.append(f"NFR-7 migration did not create tables: {', '.join(missing)}")
    return errors


def check_fixture_registry(root: Path) -> list[str]:
    try:
        dataset = read_fixture(root / "data" / "fixtures" / "rounds_sample.json")
        DatasetRegistry(root / "data" / "registry.json").verify(dataset)
    except Exception as exc:
        return [f"FR-1/NFR-6 fixture registry verification failed: {exc}"]
    return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=PROJECT_ROOT)
    root = parser.parse_args(argv).root.resolve()

    checks = (
        ("required Foundation files", check_required_paths),
        ("NFR-1/NFR-2 environment documentation", check_environment_documentation),
        ("NFR-7 versioned migration smoke check", check_migrations),
        ("FR-1/NFR-6 fixture and registry verification", check_fixture_registry),
    )
    failures = [failure for _, check in checks for failure in check(root)]
    if failures:
        print("FOUNDATION CHECKS FAILED:")
        for failure in failures:
            print(f"- {failure}")
        return 1

    print("FOUNDATION CHECKS PASSED:")
    for label, _ in checks:
        print(f"- {label}")
    print("PENDING (not evaluated by this Foundation checker):")
    for item in PENDING_LATER_PHASE_CHECKS:
        print(f"- {item}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
