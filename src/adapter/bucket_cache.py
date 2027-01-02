"""Local JSON cache for verified FR-5 bucket summaries."""

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from src.core.bucketing import MIN_BUCKET_SUPPORT, BucketSummary, bucket_cache_key, bucket_rounds
from src.core.datasets import Dataset
from src.core.errors import ConfigError, ValidationError
from src.core.hashing import canonical_json, canonical_sha256

_CACHE_DIRECTORY = "fr5-buckets"
_ENTRY_KEYS = frozenset({"cache_key", "result_sha256", "buckets"})
_BUCKET_KEYS = frozenset(
    {"map", "site", "attackers_alive", "defenders_alive", "n", "retake_wins", "low_confidence"}
)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


def _bucket_payload(buckets: tuple[BucketSummary, ...]) -> list[dict[str, object]]:
    return [
        {
            "map": bucket.map,
            "site": bucket.site,
            "attackers_alive": bucket.attackers_alive,
            "defenders_alive": bucket.defenders_alive,
            "n": bucket.n,
            "retake_wins": bucket.retake_wins,
            "low_confidence": bucket.low_confidence,
        }
        for bucket in buckets
    ]


def _decode_buckets(payload: object, dataset: Dataset) -> tuple[BucketSummary, ...] | None:
    if not isinstance(payload, list):
        return None

    buckets: list[BucketSummary] = []
    keys: list[tuple[str, str, int, int]] = []
    for item in payload:
        if not isinstance(item, dict) or set(item) != _BUCKET_KEYS:
            return None
        map_name = item["map"]
        site = item["site"]
        attackers_alive = item["attackers_alive"]
        defenders_alive = item["defenders_alive"]
        n = item["n"]
        retake_wins = item["retake_wins"]
        low_confidence = item["low_confidence"]
        if not isinstance(map_name, str) or not map_name:
            return None
        if not isinstance(site, str) or not site:
            return None
        if type(attackers_alive) is not int or attackers_alive < 0:
            return None
        if type(defenders_alive) is not int or defenders_alive < 0:
            return None
        if type(n) is not int or n < 1:
            return None
        if type(retake_wins) is not int or not 0 <= retake_wins <= n:
            return None
        if type(low_confidence) is not bool or low_confidence is not (n < MIN_BUCKET_SUPPORT):
            return None

        keys.append((map_name, site, attackers_alive, defenders_alive))
        buckets.append(
            BucketSummary(
                map=map_name,
                site=site,
                attackers_alive=attackers_alive,
                defenders_alive=defenders_alive,
                n=n,
                retake_wins=retake_wins,
                low_confidence=low_confidence,
                dataset_id=dataset.header.dataset_id,
                dataset_sha256=dataset.header.sha256,
                synthetic=dataset.header.synthetic,
                synthetic_label="SYNTHETIC" if dataset.header.synthetic else None,
            )
        )

    if keys != sorted(set(keys)):
        return None
    return tuple(buckets)


class BucketCache:
    """Persist bucket statistics locally under a content-addressed filename."""

    def __init__(self, cache_dir: Path) -> None:
        self._directory = Path(cache_dir) / _CACHE_DIRECTORY

    def get_or_compute(self, dataset: Dataset) -> tuple[BucketSummary, ...]:
        """Return verified cached buckets or compute and atomically cache them."""
        key = bucket_cache_key(dataset)
        path = self._entry_path(key)
        cached = self._read(path, key, dataset)
        if cached is not None:
            return cached

        buckets = bucket_rounds(dataset)
        self._write(path, key, buckets)
        return buckets

    def _entry_path(self, key: str) -> Path:
        if self._directory.is_symlink():
            raise ConfigError("FR-5 cache directory must not be a symbolic link")
        if self._directory.exists() and not self._directory.is_dir():
            raise ConfigError("FR-5 cache directory must be a directory")
        return self._directory / f"{key}.json"

    @staticmethod
    def _read(path: Path, key: str, dataset: Dataset) -> tuple[BucketSummary, ...] | None:
        if path.is_symlink():
            return None
        try:
            document = json.loads(
                path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object
            )
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
            return None
        if not isinstance(document, dict) or set(document) != _ENTRY_KEYS:
            return None
        if document["cache_key"] != key:
            return None
        payload = document["buckets"]
        try:
            result_sha256 = canonical_sha256(payload)
        except ValidationError:
            return None
        if document["result_sha256"] != result_sha256:
            return None
        return _decode_buckets(payload, dataset)

    def _write(self, path: Path, key: str, buckets: tuple[BucketSummary, ...]) -> None:
        self._directory.mkdir(parents=True, exist_ok=True)
        if self._directory.is_symlink():
            raise ConfigError("FR-5 cache directory must not be a symbolic link")
        payload = _bucket_payload(buckets)
        document = {
            "cache_key": key,
            "result_sha256": canonical_sha256(payload),
            "buckets": payload,
        }
        encoded = canonical_json(document)
        file_descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{key}.", suffix=".tmp", dir=self._directory
        )
        try:
            with os.fdopen(file_descriptor, "w", encoding="utf-8", newline="\n") as cache_file:
                cache_file.write(encoded)
                cache_file.flush()
                os.fsync(cache_file.fileno())
            os.replace(temporary_name, path)
        except BaseException:
            try:
                Path(temporary_name).unlink(missing_ok=True)
            except OSError:
                pass
            raise
