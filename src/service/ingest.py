"""Dataset ingest use case (FR-3).

Validates and hashes the source data, stores it, writes the registry entry,
and appends one audit entry. Re-ingesting identical content writes nothing.
Every conflict is detected before the first write.
"""

import logging
import sqlite3
from dataclasses import dataclass
from typing import Literal

from src.adapter.audit import AuditLog
from src.adapter.database import transaction
from src.adapter.fixture import read_fixture
from src.adapter.registry import DatasetRegistry
from src.adapter.store import DatasetStore
from src.core.datasets import Dataset, verify_registration
from src.core.errors import DataIntegrityError, NotConfigured, ValidationError
from src.service.config import Settings
from src.service.context import ACTOR_CLI, Clock, database_session, utc_now
from src.service.logging_config import dataset_id_var, log_event

logger = logging.getLogger(__name__)

IngestStatus = Literal["ingested", "registered", "noop"]


@dataclass(frozen=True)
class IngestResult:
    dataset_id: str
    sha256: str
    row_count: int
    synthetic: bool
    status: IngestStatus


def _read_source(settings: Settings) -> Dataset:
    if settings.source == "grid":
        raise NotConfigured(
            "source: ingest from GRID is disabled because the GRID API contract has not been "
            "verified against official documentation (ADR-0001)"
        )
    dataset = read_fixture(settings.fixture_path)
    if dataset.header.dataset_id != settings.dataset_id:
        raise ValidationError(
            f"dataset_id: {settings.fixture_path.name} contains dataset "
            f"{dataset.header.dataset_id!r}, not the requested {settings.dataset_id!r}",
            remediation="Pass the dataset_id declared in the fixture header to --dataset-id.",
        )
    return dataset


def _conflict(dataset: Dataset, where: str, existing_sha256: str) -> DataIntegrityError:
    return DataIntegrityError(
        f"dataset {dataset.header.dataset_id!r} already exists in the {where} with different "
        f"content (existing sha256 {existing_sha256}, offered sha256 {dataset.header.sha256})",
        field="sha256" if existing_sha256 != dataset.header.sha256 else "header",
        remediation="Datasets are immutable. Ingest changed content under a new dataset_id.",
    )


def ingest_dataset(settings: Settings, *, now: Clock = utc_now) -> IngestResult:
    dataset_token = dataset_id_var.set(settings.dataset_id)
    try:
        return _ingest_dataset(settings, now=now)
    finally:
        dataset_id_var.reset(dataset_token)


def _ingest_dataset(settings: Settings, *, now: Clock) -> IngestResult:
    dataset = _read_source(settings)
    header = dataset.header
    registry = DatasetRegistry(settings.registry_path)
    registered = registry.find(header.dataset_id)
    if registered is not None and registered != header:
        raise _conflict(dataset, "registry", registered.sha256)

    try:
        with database_session(settings, now=now) as connection:
            store = DatasetStore(connection)
            stored = store.find_header(header.dataset_id)
            if stored is not None:
                if stored != header:
                    raise _conflict(dataset, "database", stored.sha256)
                verify_registration(store.load_dataset(header.dataset_id), header)
            status: IngestStatus
            if stored is None:
                status = "ingested"
            elif registered is None:
                status = "registered"
            else:
                status = "noop"
            if status != "noop":
                with transaction(connection):
                    if stored is None:
                        store.insert_dataset(dataset)
                    AuditLog(connection).append(
                        ts=now(),
                        actor=ACTOR_CLI,
                        action="dataset_ingest",
                        target=f"dataset:{header.dataset_id}",
                        dataset_id=header.dataset_id,
                        model_sha256=None,
                        outcome=status,
                    )
    except sqlite3.Error as exc:
        raise DataIntegrityError(
            f"dataset {header.dataset_id!r}: database operation failed and no partial data "
            f"was kept: {exc}",
            remediation="Check database_path (C9_DATABASE_PATH) and run the ingest again.",
        ) from exc

    if registered is None:
        registry.register(header)
    result = IngestResult(
        dataset_id=header.dataset_id,
        sha256=header.sha256,
        row_count=header.row_count,
        synthetic=header.synthetic,
        status=status,
    )
    log_event(
        logger,
        logging.INFO,
        "ingest_completed",
        status=result.status,
        source=settings.source,
        sha256=result.sha256,
        row_count=result.row_count,
        synthetic=result.synthetic,
    )
    return result
