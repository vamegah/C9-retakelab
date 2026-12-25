"""Command line entry point: ``python -m src.cli <command>``.

Commands in the Foundation phase:

* ``ingest --source fixture|grid --dataset-id X`` (FR-3)
* ``serve`` (starts the HTTP service; migrations run on start, FR-4)

CLI flags are the highest configuration layer (NFR-1). Failures print one
``error: <code>: <message>`` line to stderr and exit non-zero, without a traceback.
"""

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from src.core.errors import ConfigError, RetakeLabError
from src.service.config import Settings, load_settings
from src.service.grid_ingest import ingest_grid_source
from src.service.ingest import ingest_dataset
from src.service.logging_config import configure_logging, log_event, shutdown_logging

logger = logging.getLogger("src.cli")

EXIT_OK: Final = 0
EXIT_ERROR: Final = 1
EXIT_CONFIG: Final = 2


def _build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", type=Path, help="YAML configuration file")
    common.add_argument("--source", choices=("fixture", "grid"), help="data source")
    common.add_argument(
        "--dataset-id",
        dest="dataset_id",
        help="fixture or normalized dataset identifier; raw GRID ingest uses per-series IDs",
    )
    common.add_argument(
        "--log-level",
        dest="log_level",
        choices=("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"),
        help="log level",
    )

    parser = argparse.ArgumentParser(prog="python -m src.cli", description="C9 RetakeLab")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "ingest",
        parents=[common],
        help="validate, hash, store and register a dataset (idempotent)",
    )
    serve = commands.add_parser("serve", parents=[common], help="start the HTTP service")
    serve.add_argument("--host", help="bind address")
    serve.add_argument("--port", type=int, help="bind port")
    return parser


def _report(error: RetakeLabError) -> None:
    print(f"error: {error.code}: {error.message}", file=sys.stderr)
    print(f"remediation: {error.remediation}", file=sys.stderr)


def _ingest(settings: Settings) -> int:
    if settings.source == "grid":
        result = ingest_grid_source(settings)
        return EXIT_ERROR if result.series_failed else EXIT_OK
    ingest_dataset(settings)
    return EXIT_OK


def _serve(settings: Settings) -> int:
    # Imported here so that `ingest` does not load the HTTP stack.
    import uvicorn

    from src.service.app import create_app

    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
        log_config=None,
        access_log=False,
    )
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    arguments = vars(_build_parser().parse_args(argv))
    command = arguments.pop("command")
    config_file = arguments.pop("config")
    try:
        settings = load_settings(arguments, config_file=config_file)
    except ConfigError as error:
        _report(error)
        return EXIT_CONFIG

    try:
        configure_logging(
            level=settings.log_level,
            log_file=settings.log_file,
            max_bytes=settings.log_max_bytes,
            backup_count=settings.log_backup_count,
        )
    except OSError as exc:
        _report(ConfigError(f"log_file: cannot open {settings.log_file}: {exc.strerror}"))
        return EXIT_CONFIG
    try:
        return _ingest(settings) if command == "ingest" else _serve(settings)
    except RetakeLabError as error:
        log_event(
            logger,
            logging.ERROR,
            f"{command}_failed",
            code=error.code,
            reason=error.message,
            remediation=error.remediation,
        )
        _report(error)
        return EXIT_CONFIG if isinstance(error, ConfigError) else EXIT_ERROR
    except Exception:
        logger.exception(f"{command}_crashed")
        _report(RetakeLabError(f"{command} stopped on an unexpected error; see the log file."))
        return EXIT_ERROR
    finally:
        shutdown_logging()


if __name__ == "__main__":
    sys.exit(main())
