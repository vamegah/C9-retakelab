"""Verified synthetic state-bucket aggregation (FR-5)."""

from dataclasses import replace

import pytest

from src.core.bucketing import bucket_rounds
from src.core.datasets import Dataset, parse_dataset_document
from src.core.errors import DataIntegrityError
from tests.helpers import make_document, make_round


def _dataset(rounds: list[dict[str, object]]) -> Dataset:
    return parse_dataset_document(make_document(rounds=rounds))


@pytest.mark.parametrize(("n", "low_confidence"), [(29, True), (30, False)])
def test_bucket_marks_only_support_below_30_as_low_confidence(n: int, low_confidence: bool) -> None:
    dataset = _dataset(
        [
            make_round(
                index,
                map="Ascent",
                site="A",
                attackers_alive_at_plant=3,
                defenders_alive_at_plant=2,
                retake_won=index % 2 == 0,
            )
            for index in range(n)
        ]
    )

    result = bucket_rounds(dataset)

    assert len(result) == 1
    assert result[0].n == n
    assert result[0].retake_wins == (n + 1) // 2
    assert result[0].low_confidence is low_confidence
    assert result[0].dataset_id == dataset.header.dataset_id
    assert result[0].dataset_sha256 == dataset.header.sha256
    assert result[0].synthetic is True
    assert result[0].synthetic_label == "SYNTHETIC"


def test_bucket_groups_by_exactly_map_site_and_alive_counts() -> None:
    dataset = _dataset(
        [
            make_round(
                0,
                map="Ascent",
                site="A",
                attackers_alive_at_plant=3,
                defenders_alive_at_plant=2,
                retake_won=True,
            ),
            make_round(
                1,
                map="Ascent",
                site="A",
                attackers_alive_at_plant=3,
                defenders_alive_at_plant=2,
                retake_won=False,
            ),
            make_round(2, map="Bind", site="A", attackers_alive_at_plant=3),
            make_round(3, map="Ascent", site="B", attackers_alive_at_plant=3),
            make_round(4, map="Ascent", site="A", attackers_alive_at_plant=4),
            make_round(5, map="Ascent", site="A", defenders_alive_at_plant=4),
        ]
    )

    result = bucket_rounds(dataset)

    assert len(result) == 5
    shared = next(
        bucket
        for bucket in result
        if (bucket.map, bucket.site, bucket.attackers_alive, bucket.defenders_alive)
        == ("Ascent", "A", 3, 2)
    )
    assert (shared.n, shared.retake_wins) == (2, 1)


def test_empty_dataset_returns_no_buckets() -> None:
    assert bucket_rounds(_dataset([])) == ()


def test_bucket_rejects_dataset_with_checksum_mismatch() -> None:
    dataset = _dataset([make_round(0)])
    corrupt = replace(
        dataset,
        header=dataset.header.model_copy(update={"sha256": "d" * 64}),
    )

    with pytest.raises(DataIntegrityError, match="sha256 mismatch"):
        bucket_rounds(corrupt)


def test_bucket_output_is_input_order_independent_and_deterministic_100_runs() -> None:
    rows = [make_round(index, site="A") for index in range(32)]
    forward = _dataset(rows)
    reverse = _dataset(list(reversed(rows)))
    expected = bucket_rounds(forward)

    assert bucket_rounds(reverse) == expected
    assert all(bucket_rounds(forward) == expected for _ in range(100))
