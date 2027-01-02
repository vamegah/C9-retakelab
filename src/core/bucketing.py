"""Deterministic post-plant state bucketing (FR-5)."""

from dataclasses import dataclass

from src.core.datasets import Dataset, verify_dataset
from src.core.errors import ValidationError
from src.core.hashing import canonical_sha256

MIN_BUCKET_SUPPORT = 30
BUCKETING_VERSION = 1


@dataclass(frozen=True)
class BucketSummary:
    map: str
    site: str
    attackers_alive: int
    defenders_alive: int
    n: int
    retake_wins: int
    low_confidence: bool
    dataset_id: str
    dataset_sha256: str
    synthetic: bool
    synthetic_label: str | None


def bucket_cache_key(dataset: Dataset) -> str:
    """Return a content-addressed key for the verified FR-5 computation."""
    if not isinstance(dataset, Dataset):
        raise ValidationError("dataset: must be a validated Dataset")
    verify_dataset(dataset)
    return canonical_sha256(
        {
            "dataset_sha256": dataset.header.sha256,
            "operation": "fr5.bucket_rounds",
            "support_threshold": MIN_BUCKET_SUPPORT,
            "version": BUCKETING_VERSION,
        }
    )


def bucket_rounds(dataset: Dataset) -> tuple[BucketSummary, ...]:
    """Group verified rounds by map, site, and alive counts without mutating input."""
    if not isinstance(dataset, Dataset):
        raise ValidationError("dataset: must be a validated Dataset")
    verify_dataset(dataset)

    counts: dict[tuple[str, str, int, int], list[int]] = {}
    for record in dataset.rounds:
        key = (
            record.map,
            record.site,
            record.attackers_alive_at_plant,
            record.defenders_alive_at_plant,
        )
        bucket_counts = counts.setdefault(key, [0, 0])
        bucket_counts[0] += 1
        bucket_counts[1] += int(record.retake_won)

    return tuple(
        BucketSummary(
            map=map_name,
            site=site,
            attackers_alive=attackers_alive,
            defenders_alive=defenders_alive,
            n=n,
            retake_wins=retake_wins,
            low_confidence=n < MIN_BUCKET_SUPPORT,
            dataset_id=dataset.header.dataset_id,
            dataset_sha256=dataset.header.sha256,
            synthetic=dataset.header.synthetic,
            synthetic_label="SYNTHETIC" if dataset.header.synthetic else None,
        )
        for (map_name, site, attackers_alive, defenders_alive), (n, retake_wins) in sorted(
            counts.items()
        )
    )
