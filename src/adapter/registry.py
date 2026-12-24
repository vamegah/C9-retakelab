"""File-backed dataset registry, ``data/registry.json`` (FR-1, NFR-6).

The registry lists every ingested dataset with its NFR-6 header block. It is
the reference that stored or bundled data is verified against before use.
"""

import json
import os
from pathlib import Path
from typing import Final

from src.core.datasets import Dataset, parse_header, verify_registration
from src.core.errors import ConfigError, DataIntegrityError, NotFoundError
from src.core.records import DatasetHeader

REGISTRY_VERSION: Final = 1
_REGISTRY_KEYS: Final = frozenset({"registry_version", "datasets"})


class DatasetRegistry:
    def __init__(self, path: Path) -> None:
        self._path = path

    @property
    def path(self) -> Path:
        return self._path

    def entries(self) -> dict[str, DatasetHeader]:
        """Return ``{dataset_id: header}``; a missing file is an empty registry."""
        try:
            text = self._path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {}
        except UnicodeDecodeError as exc:
            raise DataIntegrityError(
                f"registry {self._path.name}: not valid UTF-8", field="registry"
            ) from exc
        except OSError as exc:
            raise ConfigError(f"registry_path: cannot read {self._path}: {exc.strerror}") from exc
        try:
            document = json.loads(text)
        except json.JSONDecodeError as exc:
            raise DataIntegrityError(
                f"registry {self._path.name}: not valid JSON ({exc.msg}, line {exc.lineno})",
                field="registry",
            ) from exc
        if not isinstance(document, dict) or set(document) != _REGISTRY_KEYS:
            raise DataIntegrityError(
                f"registry {self._path.name}: expected an object with keys "
                f"{sorted(_REGISTRY_KEYS)}",
                field="registry",
            )
        if document["registry_version"] != REGISTRY_VERSION:
            raise DataIntegrityError(
                f"registry {self._path.name}: unsupported registry_version "
                f"{document['registry_version']!r}",
                field="registry_version",
            )
        if not isinstance(document["datasets"], list):
            raise DataIntegrityError(
                f"registry {self._path.name}: datasets must be a list", field="datasets"
            )
        entries: dict[str, DatasetHeader] = {}
        for index, raw in enumerate(document["datasets"]):
            try:
                header = parse_header(raw)
            except DataIntegrityError as exc:
                raise DataIntegrityError(
                    f"registry {self._path.name}: datasets[{index}]: {exc}",
                    row_index=index,
                    field=exc.field,
                ) from exc
            if header.dataset_id in entries:
                raise DataIntegrityError(
                    f"registry {self._path.name}: datasets[{index}]: duplicate dataset_id "
                    f"{header.dataset_id!r}",
                    row_index=index,
                    field="dataset_id",
                )
            entries[header.dataset_id] = header
        return entries

    def find(self, dataset_id: str) -> DatasetHeader | None:
        return self.entries().get(dataset_id)

    def get(self, dataset_id: str) -> DatasetHeader:
        entry = self.find(dataset_id)
        if entry is None:
            raise NotFoundError(
                f"dataset {dataset_id!r} is not in the registry {self._path.name}",
                remediation="Ingest it first: python -m src.cli ingest --source fixture "
                f"--dataset-id {dataset_id}",
            )
        return entry

    def verify(self, dataset: Dataset) -> None:
        """Raise unless ``dataset`` is registered and matches its entry and checksum."""
        verify_registration(dataset, self.get(dataset.header.dataset_id))

    def register(self, header: DatasetHeader) -> bool:
        """Add ``header``; return ``False`` when the identical entry already exists."""
        entries = self.entries()
        existing = entries.get(header.dataset_id)
        if existing is not None:
            if existing == header:
                return False
            raise DataIntegrityError(
                f"dataset {header.dataset_id!r} is already registered with different content "
                f"(registered sha256 {existing.sha256}, offered sha256 {header.sha256})",
                field="sha256" if existing.sha256 != header.sha256 else "header",
                remediation="Datasets are immutable. Ingest changed content under a new "
                "dataset_id.",
            )
        entries[header.dataset_id] = header
        self._write(entries)
        return True

    def _write(self, entries: dict[str, DatasetHeader]) -> None:
        document = {
            "registry_version": REGISTRY_VERSION,
            "datasets": [entries[key].model_dump(mode="json") for key in sorted(entries)],
        }
        text = json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        temporary = self._path.with_name(self._path.name + ".tmp")
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with open(temporary, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self._path)
        except OSError as exc:
            raise ConfigError(f"registry_path: cannot write {self._path}: {exc.strerror}") from exc
