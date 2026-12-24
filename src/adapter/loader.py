"""The single verified path from the registry and the database to usable data (FR-1, NFR-6)."""

from src.adapter.registry import DatasetRegistry
from src.adapter.store import DatasetStore
from src.core.datasets import Dataset, verify_registration


def load_verified_dataset(
    registry: DatasetRegistry, store: DatasetStore, dataset_id: str
) -> Dataset:
    """Return the stored dataset only if it matches its registry entry and checksum.

    Raises ``NotFoundError`` when the dataset is not registered or not ingested,
    and ``DataIntegrityError`` on any header, schema, row-count, or checksum
    mismatch. Nothing is returned for data that fails verification.
    """
    entry = registry.get(dataset_id)
    dataset = store.load_dataset(dataset_id)
    verify_registration(dataset, entry)
    return dataset
