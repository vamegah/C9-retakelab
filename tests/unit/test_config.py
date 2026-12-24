"""Layered, validated configuration and secret handling (NFR-1, NFR-2)."""

import re
from pathlib import Path

import pytest
from pydantic import ValidationError as PydanticValidationError

from src.core.errors import ConfigError
from src.service.config import CONFIG_FILE_ENV, Settings, load_settings
from tests.helpers import REPO_ROOT


def _yaml(tmp_path: Path, text: str, name: str = "app.yaml") -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def no_default_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run from a directory that has no config/app.yaml."""
    monkeypatch.chdir(tmp_path)


def test_defaults_apply_when_no_other_layer_sets_a_value(no_default_file: None) -> None:
    settings = load_settings()

    assert settings.source == "fixture"
    assert settings.dataset_id == "retakelab-synthetic-v1"
    assert settings.database_path == Path("var/retakelab.db")
    assert settings.log_level == "INFO"
    assert (settings.host, settings.port) == ("127.0.0.1", 8000)
    assert settings.grid_api_key is None


def test_yaml_overrides_defaults(tmp_path: Path) -> None:
    config = _yaml(tmp_path, "port: 9001\nlog_level: DEBUG\n")

    settings = load_settings(config_file=config)

    assert (settings.port, settings.log_level) == (9001, "DEBUG")
    assert settings.host == "127.0.0.1"


def test_environment_overrides_yaml(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = _yaml(tmp_path, "port: 9001\nlog_level: DEBUG\n")
    monkeypatch.setenv("C9_PORT", "9002")

    settings = load_settings(config_file=config)

    assert (settings.port, settings.log_level) == (9002, "DEBUG")


def test_cli_overrides_environment_and_yaml(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _yaml(tmp_path, "port: 9001\nlog_level: DEBUG\nhost: 0.0.0.0\n")
    monkeypatch.setenv("C9_PORT", "9002")
    monkeypatch.setenv("C9_LOG_LEVEL", "WARNING")

    settings = load_settings({"port": 9003}, config_file=config)

    assert settings.port == 9003  # CLI
    assert settings.log_level == "WARNING"  # environment
    assert settings.host == "0.0.0.0"  # YAML
    assert settings.source == "fixture"  # default


def test_cli_flags_that_were_not_given_do_not_mask_lower_layers(tmp_path: Path) -> None:
    config = _yaml(tmp_path, "port: 9001\n")

    settings = load_settings({"port": None, "log_level": None}, config_file=config)

    assert settings.port == 9001


def test_explicit_config_argument_beats_the_config_file_variable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from_env = _yaml(tmp_path, "port: 9100\n", "env.yaml")
    from_cli = _yaml(tmp_path, "port: 9200\n", "cli.yaml")
    monkeypatch.setenv(CONFIG_FILE_ENV, str(from_env))

    assert load_settings().port == 9100
    assert load_settings(config_file=from_cli).port == 9200


def test_default_config_file_is_read_from_the_working_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "config").mkdir()
    _yaml(tmp_path / "config", "port: 9300\n")
    monkeypatch.chdir(tmp_path)

    assert load_settings().port == 9300


def test_empty_yaml_file_is_valid_and_changes_nothing(tmp_path: Path) -> None:
    assert load_settings(config_file=_yaml(tmp_path, "# comments only\n")).port == 8000


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("port: 70000\n", "port: Input should be less than or equal to 65535"),
        ("port: 0\n", "port: Input should be greater than or equal to 1"),
        ("port: eighty\n", "port: Input should be a valid integer"),
        ("log_level: LOUD\n", "log_level: Input should be 'DEBUG', 'INFO'"),
        ("source: api\n", "source: Input should be 'fixture' or 'grid'"),
        ("dataset_id: ../etc\n", "dataset_id: String should match pattern"),
        ("log_max_bytes: 10\n", "log_max_bytes: Input should be greater than or equal to 1024"),
        ("log_backup_count: 0\n", "log_backup_count: Input should be greater than or equal to 1"),
        ("host: ''\n", "host: String should have at least 1 character"),
        ("databse_path: typo.db\n", "databse_path: Extra inputs are not permitted"),
    ],
)
def test_invalid_yaml_value_fails_with_a_field_level_message(
    tmp_path: Path, text: str, expected: str
) -> None:
    with pytest.raises(ConfigError) as caught:
        load_settings(config_file=_yaml(tmp_path, text))

    assert caught.value.code == "C9-CONFIG-005"
    assert expected in str(caught.value)


def test_invalid_environment_value_fails_with_a_field_level_message(
    no_default_file: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("C9_PORT", "not-a-number")

    with pytest.raises(ConfigError, match="^port: Input should be a valid integer"):
        load_settings()


def test_invalid_cli_value_fails_with_a_field_level_message(no_default_file: None) -> None:
    with pytest.raises(ConfigError, match="^dataset_id: String should match pattern"):
        load_settings({"dataset_id": "has space"})


def test_every_invalid_field_is_reported(tmp_path: Path) -> None:
    config = _yaml(tmp_path, "port: 0\nlog_level: LOUD\nsource: api\n")

    with pytest.raises(ConfigError) as caught:
        load_settings(config_file=config)

    message = str(caught.value)
    assert all(f"{field}: " in message for field in ("port", "log_level", "source"))


def test_error_message_does_not_echo_the_rejected_value(
    no_default_file: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("C9_LOG_MAX_BYTES", "value-that-must-not-be-echoed")

    with pytest.raises(ConfigError) as caught:
        load_settings()

    assert "value-that-must-not-be-echoed" not in str(caught.value)


def test_missing_explicit_config_file_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(ConfigError, match="^config_file: .*absent.yaml does not exist"):
        load_settings(config_file=tmp_path / "absent.yaml")

    monkeypatch.setenv(CONFIG_FILE_ENV, str(tmp_path / "absent-env.yaml"))
    with pytest.raises(ConfigError, match="^config_file: .*absent-env.yaml does not exist"):
        load_settings()


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("port: [1, 2\n", "is not valid YAML at line"),
        ("- port\n- 8000\n", "must contain a mapping"),
        ("just a string\n", "must contain a mapping"),
    ],
)
def test_malformed_config_file_is_an_error(tmp_path: Path, text: str, expected: str) -> None:
    with pytest.raises(ConfigError, match=expected) as caught:
        load_settings(config_file=_yaml(tmp_path, text))

    assert str(caught.value).startswith("config_file: ")


def test_grid_source_without_the_required_secret_fails_startup_validation(
    no_default_file: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(ConfigError, match="^grid_api_key: .*required secret is missing"):
        load_settings({"source": "grid"})

    monkeypatch.setenv("C9_SOURCE", "grid")
    monkeypatch.setenv("C9_GRID_API_KEY", "")
    with pytest.raises(ConfigError, match="^grid_api_key: .*required secret is missing"):
        load_settings()


def test_secret_is_accepted_from_the_environment_and_never_rendered(
    no_default_file: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("C9_GRID_API_KEY", "test-only-not-a-real-key")

    settings = load_settings({"source": "grid"})

    assert settings.grid_api_key is not None
    assert settings.grid_api_key.get_secret_value() == "test-only-not-a-real-key"
    for rendered in (repr(settings), str(settings), str(settings.model_dump())):
        assert "test-only-not-a-real-key" not in rendered
    assert "test-only-not-a-real-key" not in settings.model_dump_json()


def test_fixture_source_does_not_require_the_secret(no_default_file: None) -> None:
    assert load_settings({"source": "fixture"}).grid_api_key is None


def test_secret_in_the_config_file_is_refused(tmp_path: Path) -> None:
    config = _yaml(tmp_path, "source: grid\ngrid_api_key: test-only-not-a-real-key\n")

    with pytest.raises(ConfigError, match="^grid_api_key: secrets must not be stored in") as c:
        load_settings(config_file=config)

    assert "C9_GRID_API_KEY" in c.value.remediation
    assert "test-only-not-a-real-key" not in str(c.value)


def test_unrelated_c9_variables_are_ignored(
    no_default_file: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("C9_API_URL", "http://127.0.0.1:8000")

    assert load_settings().port == 8000


def test_settings_are_immutable(no_default_file: None) -> None:
    settings = load_settings()

    with pytest.raises(PydanticValidationError):
        settings.port = 1  # type: ignore[misc]


def test_repository_config_file_is_valid_and_documents_every_default() -> None:
    documented = load_settings(config_file=REPO_ROOT / "config" / "app.yaml")
    text = (REPO_ROOT / "config" / "app.yaml").read_text(encoding="utf-8")
    keys = set(re.findall(r"^([a-z_]+):", text, flags=re.MULTILINE))

    assert documented.model_dump() == Settings().model_dump()
    assert keys == set(Settings.model_fields) - {"grid_api_key"}


def test_env_example_lists_every_key_and_contains_no_secret_value() -> None:
    text = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    entries = dict(re.findall(r"^(C9_[A-Z0-9_]+)=(.*)$", text, flags=re.MULTILINE))
    expected = {f"C9_{name.upper()}" for name in Settings.model_fields} | {CONFIG_FILE_ENV}

    assert set(entries) == expected
    assert entries["C9_GRID_API_KEY"].strip() == ""
