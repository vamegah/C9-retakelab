"""Startup readiness evaluation (NFR-4 readiness, NFR-6, NFR-7, NFR-21).

Foundation scope: configuration loaded, migrations applied, and the active
dataset verified against the registry and its checksum. The model check
required by NFR-4 is added with the model registry (FR-7, FR-8).
"""

import logging
import sqlite3
from dataclasses import dataclass

from src.adapter.audit import AuditLog
from src.adapter.database import transaction
from src.adapter.loader import load_verified_dataset
from src.adapter.registry import DatasetRegistry
from src.adapter.store import DatasetStore
from src.core.errors import ConfigError, DataIntegrityError, RetakeLabError
from src.core.records import DatasetHeader
from src.service.config import Settings
from src.service.context import ACTOR_SERVICE, Clock, database_session, utc_now
from src.service.logging_config import dataset_id_var, log_event

logger = logging.getLogger(__name__)

CHECK_OK = "ok"
CHECK_FAILED = "failed"
CHECK_NOT_RUN = "not_run"
# The model registry (FR-7, FR-8) does not exist yet, so readiness says so literally
# instead of implying that a model was checked.
CHECK_NOT_IMPLEMENTED = "not_implemented"


@dataclass(frozen=True)
class Readiness:
    checks: dict[str, str]
    dataset: DatasetHeader | None
    error: RetakeLabError | None

    @property
    def ready(self) -> bool:
        return self.error is None


def _audit_load(connection: sqlite3.Connection, dataset_id: str, outcome: str, now: Clock) -> None:
    with transaction(connection):
        AuditLog(connection).append(
            ts=now(),
            actor=ACTOR_SERVICE,
            action="dataset_load",
            target=f"dataset:{dataset_id}",
            dataset_id=dataset_id,
            model_sha256=None,
            outcome=outcome,
        )


def evaluate_readiness(settings: Settings, *, now: Clock = utc_now) -> Readiness:
    """Apply migrations and verify the active dataset; never raises ``RetakeLabError``."""
    dataset_token = dataset_id_var.set(settings.dataset_id)
    try:
        return _evaluate_readiness(settings, now=now)
    finally:
        dataset_id_var.reset(dataset_token)


def _evaluate_readiness(settings: Settings, *, now: Clock) -> Readiness:
    checks = {
        "config": CHECK_OK,
        "migrations": CHECK_NOT_RUN,
        "dataset": CHECK_NOT_RUN,
        "model": CHECK_NOT_IMPLEMENTED,
    }
    stage = "migrations"
    try:
        with database_session(settings, now=now) as connection:
            checks["migrations"] = CHECK_OK
            stage = "dataset"
            try:
                dataset = load_verified_dataset(
                    DatasetRegistry(settings.registry_path),
                    DatasetStore(connection),
                    settings.dataset_id,
                )
            except RetakeLabError as exc:
                try:
                    _audit_load(connection, settings.dataset_id, f"rejected:{exc.code}", now)
                except sqlite3.Error:
                    logger.exception("audit_write_failed")
                raise
            _audit_load(connection, settings.dataset_id, "verified", now)
            checks["dataset"] = CHECK_OK
    except sqlite3.Error as exc:
        error: RetakeLabError = (
            ConfigError(f"database_path: database error during startup: {exc}")
            if stage == "migrations"
            else DataIntegrityError(f"dataset {settings.dataset_id!r}: database error: {exc}")
        )
        return _not_ready(checks, stage, error)
    except RetakeLabError as exc:
        return _not_ready(checks, stage, exc)
    log_event(
        logger,
        logging.INFO,
        "dataset_verified",
        sha256=dataset.header.sha256,
        row_count=dataset.header.row_count,
        schema_version=dataset.header.schema_version,
        synthetic=dataset.header.synthetic,
    )
    return Readiness(checks=checks, dataset=dataset.header, error=None)


def _not_ready(checks: dict[str, str], stage: str, error: RetakeLabError) -> Readiness:
    checks[stage] = CHECK_FAILED
    log_event(
        logger,
        logging.ERROR,
        "readiness_failed",
        code=error.code,
        check=stage,
        reason=error.message,
        remediation=error.remediation,
    )
    return Readiness(checks=checks, dataset=None, error=error)
