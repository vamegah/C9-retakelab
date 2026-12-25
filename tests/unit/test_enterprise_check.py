"""Executable checks for the Foundation structural gate."""

from pathlib import Path

import yaml

from scripts.check_enterprise import (
    PROJECT_ROOT,
    check_environment_documentation,
    check_fixture_registry,
    check_migrations,
    main,
)


def test_foundation_checker_verifies_environment_migrations_and_registered_fixture(
    capsys,
) -> None:
    assert check_environment_documentation(PROJECT_ROOT) == []
    assert check_migrations(PROJECT_ROOT) == []
    assert check_fixture_registry(PROJECT_ROOT) == []

    assert main(["--root", str(PROJECT_ROOT)]) == 0
    output = capsys.readouterr().out
    assert "FOUNDATION CHECKS PASSED" in output
    assert "PENDING (not evaluated" in output


def test_environment_checker_reports_a_missing_documented_key(tmp_path: Path) -> None:
    config_path = tmp_path / "src" / "service" / "config.py"
    config_path.parent.mkdir(parents=True)
    config_path.write_text(
        (PROJECT_ROOT / "src" / "service" / "config.py").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    env_path = tmp_path / ".env.example"
    env_path.write_text(
        (PROJECT_ROOT / ".env.example").read_text(encoding="utf-8").replace("C9_PORT=8000\n", ""),
        encoding="utf-8",
    )

    errors = check_environment_documentation(tmp_path)

    assert errors == ["NFR-1/NFR-2 .env.example is missing C9_PORT"]


def test_environment_checker_requires_the_unprefixed_data_root_alias(tmp_path: Path) -> None:
    config_path = tmp_path / "src" / "service" / "config.py"
    config_path.parent.mkdir(parents=True)
    config_path.write_text(
        (PROJECT_ROOT / "src" / "service" / "config.py").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    env_path = tmp_path / ".env.example"
    env_path.write_text(
        (PROJECT_ROOT / ".env.example")
        .read_text(encoding="utf-8")
        .replace(
            "STL_DATA_DIR=C:/path/to/stl-hackathon-2026-grid-starter\n",
            "",
        ),
        encoding="utf-8",
    )

    assert check_environment_documentation(tmp_path) == [
        "NFR-1/NFR-2 .env.example is missing STL_DATA_DIR"
    ]


def test_ci_workflow_is_valid_yaml_with_quality_and_security_jobs() -> None:
    workflow = yaml.safe_load((PROJECT_ROOT / ".github" / "workflows" / "ci.yml").read_text())

    assert set(workflow["jobs"]) == {"quality", "security"}
    assert workflow["jobs"]["quality"]["strategy"]["matrix"]["os"] == [
        "ubuntu-latest",
        "windows-latest",
    ]
    security_checkout = workflow["jobs"]["security"]["steps"][0]
    assert security_checkout["uses"] == "actions/checkout@v4"
    assert security_checkout["with"]["fetch-depth"] == 0
