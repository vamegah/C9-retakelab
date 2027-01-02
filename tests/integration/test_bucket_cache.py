"""Local content-addressed cache integration for FR-5."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

import src.adapter.bucket_cache as bucket_cache_module
from src.adapter.bucket_cache import BucketCache
from src.core.bucketing import bucket_cache_key
from src.core.datasets import Dataset, parse_dataset_document
from src.core.errors import DataIntegrityError
from tests.helpers import make_document, make_round


def _dataset(rounds: list[dict[str, object]], *, dataset_id: str = "cache-synthetic") -> Dataset:
    return parse_dataset_document(make_document(rounds=rounds, dataset_id=dataset_id))


def test_cache_miss_writes_content_addressed_entry_and_hit_avoids_recompute(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dataset = _dataset([make_round(0), make_round(1)])
    cache = BucketCache(tmp_path)

    expected = cache.get_or_compute(dataset)

    entry = tmp_path / "fr5-buckets" / f"{bucket_cache_key(dataset)}.json"
    assert entry.is_file()
    assert list(entry.parent.glob("*.tmp")) == []

    def fail_if_recomputed(_: Dataset) -> None:
        pytest.fail("valid cache entry was not used")

    monkeypatch.setattr(bucket_cache_module, "bucket_rounds", fail_if_recomputed)
    assert BucketCache(tmp_path).get_or_compute(dataset) == expected


def test_cache_key_tracks_content_but_cached_stats_use_current_dataset_identity(
    tmp_path: Path,
) -> None:
    rows = [make_round(0), make_round(1)]
    first = _dataset(rows, dataset_id="cache-synthetic-one")
    same_content = _dataset(rows, dataset_id="cache-synthetic-two")
    changed_content = _dataset([make_round(0, retake_won=False), make_round(1)])
    cache = BucketCache(tmp_path)

    first_result = cache.get_or_compute(first)
    second_result = cache.get_or_compute(same_content)
    changed_result = cache.get_or_compute(changed_content)

    assert bucket_cache_key(first) == bucket_cache_key(same_content)
    assert bucket_cache_key(changed_content) != bucket_cache_key(first)
    assert first_result[0].dataset_id == "cache-synthetic-one"
    assert second_result[0].dataset_id == "cache-synthetic-two"
    assert len(list((tmp_path / "fr5-buckets").glob("*.json"))) == 2
    assert changed_result[0].retake_wins != first_result[0].retake_wins


def test_corrupt_cache_entry_is_recomputed_and_repaired(tmp_path: Path) -> None:
    dataset = _dataset([make_round(0), make_round(1)])
    cache = BucketCache(tmp_path)
    expected = cache.get_or_compute(dataset)
    entry = tmp_path / "fr5-buckets" / f"{bucket_cache_key(dataset)}.json"
    document = json.loads(entry.read_text(encoding="utf-8"))
    document["buckets"][0]["retake_wins"] = 1 - document["buckets"][0]["retake_wins"]
    entry.write_text(json.dumps(document), encoding="utf-8")

    assert cache.get_or_compute(dataset) == expected
    assert cache.get_or_compute(dataset) == expected


def test_cache_refuses_dataset_checksum_mismatch_even_when_entry_exists(tmp_path: Path) -> None:
    dataset = _dataset([make_round(0)])
    cache = BucketCache(tmp_path)
    cache.get_or_compute(dataset)
    corrupt = replace(
        dataset,
        header=dataset.header.model_copy(update={"sha256": "d" * 64}),
    )

    with pytest.raises(DataIntegrityError, match="sha256 mismatch"):
        cache.get_or_compute(corrupt)
