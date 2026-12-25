"""Layered, validated configuration (NFR-1, NFR-2).

Precedence, lowest to highest: field defaults, the YAML file
(``config/app.yaml``), ``C9_*`` environment variables plus the explicit
``STL_DATA_DIR`` source path, CLI flags. Any invalid value raises ``ConfigError``
with a ``field: reason`` message.
"""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final, Literal

import yaml
from pydantic import AliasChoices, Field, ValidationInfo, field_validator
from pydantic import ValidationError as PydanticValidationError
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    YamlConfigSettingsSource,
)

from src.core.errors import ConfigError
from src.core.records import Identifier

ENV_PREFIX: Final = "C9_"
CONFIG_FILE_ENV: Final = "C9_CONFIG_FILE"
STL_DATA_DIR_ENV: Final = "STL_DATA_DIR"
DEFAULT_CONFIG_FILE: Final = Path("config/app.yaml")
DEFAULT_DATASET_ID: Final = "retakelab-synthetic-v1"
SECRET_FIELDS: Final[frozenset[str]] = frozenset()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix=ENV_PREFIX,
        extra="forbid",
        frozen=True,
        loc_by_alias=False,
        populate_by_name=True,
    )

    source: Literal["fixture", "grid"] = "fixture"
    dataset_id: Identifier = DEFAULT_DATASET_ID
    stl_data_dir: Path | None = Field(
        default=None,
        validation_alias=AliasChoices(STL_DATA_DIR_ENV, "stl_data_dir"),
        validate_default=True,
    )
    fixture_path: Path = Path("data/fixtures/rounds_sample.json")
    registry_path: Path = Path("data/registry.json")
    database_path: Path = Path("var/retakelab.db")
    migrations_dir: Path = Path("migrations")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_file: Path = Path("var/log/retakelab.jsonl")
    log_max_bytes: int = Field(default=1_048_576, ge=1024)
    log_backup_count: int = Field(default=5, ge=1, le=100)
    host: str = Field(default="127.0.0.1", min_length=1)
    port: int = Field(default=8000, ge=1, le=65535)

    @field_validator("stl_data_dir", mode="before")
    @classmethod
    def _empty_source_root_is_unset(cls, value: Any) -> Any:
        if value == "":
            return None
        return value

    @field_validator("stl_data_dir")
    @classmethod
    def _source_root_required_for_grid(
        cls, value: Path | None, info: ValidationInfo
    ) -> Path | None:
        if info.data.get("source") == "grid":
            if value is None:
                raise ValueError("STL_DATA_DIR is required when source is 'grid'")
            if not value.is_dir():
                raise ValueError("must be an existing directory")
        return value

    @field_validator("dataset_id")
    @classmethod
    def _dataset_id_only_for_fixture_or_normalized_data(
        cls, value: str, info: ValidationInfo
    ) -> str:
        if info.data.get("source") == "grid" and value != DEFAULT_DATASET_ID:
            raise ValueError("dataset_id applies only to fixture or normalized Dataset records")
        return value

    @field_validator("dataset_id")
    @classmethod
    def _dataset_id_only_for_normalized_data(cls, value: str, info: ValidationInfo) -> str:
        if info.data.get("source") == "grid" and value != DEFAULT_DATASET_ID:
            raise ValueError("dataset_id applies only to fixture or normalized Dataset records")
        return value


def _resolve_config_file(config_file: Path | None) -> Path | None:
    """Return the YAML file to read, or ``None`` when only the optional default is absent."""
    explicit = config_file
    if explicit is None and os.environ.get(CONFIG_FILE_ENV):
        explicit = Path(os.environ[CONFIG_FILE_ENV])
    if explicit is not None:
        if not explicit.is_file():
            raise ConfigError(f"config_file: {explicit} does not exist")
        return explicit
    return DEFAULT_CONFIG_FILE if DEFAULT_CONFIG_FILE.is_file() else None


def _check_yaml(path: Path) -> None:
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f" at line {mark.line + 1}" if mark is not None else ""
        raise ConfigError(f"config_file: {path} is not valid YAML{where}") from exc
    except (OSError, UnicodeDecodeError) as exc:
        raise ConfigError(f"config_file: {path} cannot be read") from exc
    if document is None:
        return
    if not isinstance(document, dict):
        raise ConfigError(f"config_file: {path} must contain a mapping of setting names to values")
    for name in sorted(SECRET_FIELDS & {str(key) for key in document}):
        raise ConfigError(
            f"{name}: secrets must not be stored in {path}",
            remediation=f"Remove {name} from the file and set {ENV_PREFIX}{name.upper()} in the "
            "environment instead.",
        )


def _field_messages(exc: PydanticValidationError) -> str:
    messages = []
    for error in exc.errors(include_url=False, include_context=False, include_input=False):
        field = ".".join(str(part) for part in error["loc"]) or "settings"
        messages.append(f"{field}: {error['msg']}")
    return "; ".join(messages)


def load_settings(
    cli_overrides: Mapping[str, object] | None = None, *, config_file: Path | None = None
) -> Settings:
    """Build validated settings from every layer or raise ``ConfigError``."""
    yaml_file = _resolve_config_file(config_file)
    if yaml_file is not None:
        _check_yaml(yaml_file)

    class _LayeredSettings(Settings):
        @classmethod
        def settings_customise_sources(
            cls,
            settings_cls: type[BaseSettings],
            init_settings: PydanticBaseSettingsSource,
            env_settings: PydanticBaseSettingsSource,
            dotenv_settings: PydanticBaseSettingsSource,
            file_secret_settings: PydanticBaseSettingsSource,
        ) -> tuple[PydanticBaseSettingsSource, ...]:
            sources: tuple[PydanticBaseSettingsSource, ...] = (init_settings, env_settings)
            if yaml_file is not None:
                sources += (YamlConfigSettingsSource(settings_cls, yaml_file=yaml_file),)
            return sources

    overrides: dict[str, Any] = {
        name: value for name, value in (cli_overrides or {}).items() if value is not None
    }
    try:
        return _LayeredSettings(**overrides)
    except PydanticValidationError as exc:
        raise ConfigError(_field_messages(exc)) from exc
