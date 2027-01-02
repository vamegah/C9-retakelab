"""Determinism checks for contextual benchmarks (FR-38)."""

from src.core.benchmarks import BenchmarkEvidence, compare_benchmarks
from src.core.hashing import canonical_sha256
from src.core.metric_provenance import MetricProvenance, SourceDigest


def _evidence(entity_id: str, value: int, n: int) -> BenchmarkEvidence:
    return BenchmarkEvidence(
        entity_type="competition",
        entity_id=entity_id,
        metric_id="SYNTH-METRIC",
        metric_definition_id="SYNTH-DEFINITION-1",
        dataset_id="SYNTHETIC-SYNTH-DATASET-1",
        dataset_sha256="a" * 64,
        context=(("map", "SYNTH-MAP-1"), ("stage", "SYNTH-STAGE-1")),
        value=value,
        n=n,
        provenance=(
            MetricProvenance(
                series_id=f"SYNTH-SERIES-{entity_id}",
                game_id=f"SYNTH-GAME-{entity_id}",
                session="1",
                event_ids=(f"SYNTH-EVENT-{entity_id}",),
                source_digests=(SourceDigest("event_feed", "b" * 64),),
            ),
        ),
    )


def test_benchmark_comparisons_are_deterministic_across_one_hundred_runs() -> None:
    evidence = [
        _evidence("SYNTH-COMP-C", 3, 30),
        _evidence("SYNTH-COMP-A", 1, 10),
        _evidence("SYNTH-COMP-B", 2, 20),
    ]

    hashes = {
        canonical_sha256(
            [
                {
                    "left": item.left.entity_id,
                    "left_value": str(item.left.value),
                    "left_n": item.left_n,
                    "right": item.right.entity_id,
                    "right_value": str(item.right.value),
                    "right_n": item.right_n,
                    "difference": str(item.difference),
                    "dataset_id": item.left.dataset_id,
                    "dataset_sha256": item.left.dataset_sha256,
                    "context": item.context,
                    "note": item.note,
                    "left_provenance": [
                        {
                            "series_id": source.series_id,
                            "game_id": source.game_id,
                            "session": source.session,
                            "event_ids": source.event_ids,
                            "source_digests": [
                                {"source": digest.source, "sha256": digest.sha256}
                                for digest in source.source_digests
                            ],
                        }
                        for source in item.left.provenance
                    ],
                    "right_provenance": [
                        {
                            "series_id": source.series_id,
                            "game_id": source.game_id,
                            "session": source.session,
                            "event_ids": source.event_ids,
                            "source_digests": [
                                {"source": digest.source, "sha256": digest.sha256}
                                for digest in source.source_digests
                            ],
                        }
                        for source in item.right.provenance
                    ],
                }
                for item in compare_benchmarks(evidence)
            ]
        )
        for _ in range(100)
    }

    assert len(hashes) == 1
