"""Deterministic source-input fingerprints for emitted metrics (FR-33)."""

from src.core.metric_provenance import MetricProvenance, SourceDigest


def _provenance(digests: tuple[SourceDigest, ...]) -> MetricProvenance:
    return MetricProvenance(
        series_id="SYNTH-SERIES-1",
        game_id="SYNTH-GAME-1",
        session="1",
        event_ids=("SYNTH-EVENT-1",),
        source_digests=digests,
    )


def test_source_dataset_fingerprint_is_order_independent_and_content_addressed() -> None:
    feed = SourceDigest("event_feed", "a" * 64)
    metadata = SourceDigest("games_metadata", "b" * 64)

    first = _provenance((feed, metadata)).source_dataset_sha256
    reversed_order = _provenance((metadata, feed)).source_dataset_sha256
    changed_source = _provenance(
        (feed, SourceDigest("games_metadata", "c" * 64))
    ).source_dataset_sha256

    assert first == reversed_order
    assert first != changed_source
    assert len(first) == 64
