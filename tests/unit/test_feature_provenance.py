"""Field mapping and provenance requirements for supported features (FR-33)."""

from decimal import Decimal

import pytest

from src.core.errors import ValidationError
from src.core.features import FeatureMapping, FeatureSample, MetricProvenance, summarize_feature


def _mapping() -> FeatureMapping:
    return FeatureMapping(
        feature_id="synthetic-feature",
        source_fields=("event.synthetic_numerator", "game.synthetic_denominator"),
        eligibility_rule="session_valid and finished",
        numerator_field="event.synthetic_numerator",
        denominator_field="game.synthetic_denominator",
        support_unit="synthetic-game",
    )


def _provenance(suffix: str = "1") -> MetricProvenance:
    return MetricProvenance(
        dataset_id="synthetic-dataset",
        dataset_sha256="a" * 64,
        series_id=f"SYNTH-SERIES-{suffix}",
        game_id=f"SYNTH-GAME-{suffix}",
        session="1",
        event_ids=(f"SYNTH-EVENT-{suffix}",),
    )


def test_feature_summary_preserves_zero_excludes_missing_and_ineligible_samples() -> None:
    samples = [
        FeatureSample(
            feature_id="synthetic-feature",
            support_id="SYNTH-GAME-1",
            eligible=True,
            source_values={"event.synthetic_numerator": 0, "game.synthetic_denominator": 1},
            provenance=_provenance(),
        ),
        FeatureSample(
            feature_id="synthetic-feature",
            support_id="SYNTH-GAME-2",
            eligible=True,
            source_values={"game.synthetic_denominator": 1},
            provenance=_provenance("2"),
        ),
        FeatureSample(
            feature_id="synthetic-feature",
            support_id="SYNTH-GAME-3",
            eligible=False,
            source_values={"event.synthetic_numerator": 7, "game.synthetic_denominator": 1},
            provenance=_provenance("3"),
        ),
    ]

    result = summarize_feature(_mapping(), samples)

    assert result.numerator == Decimal(0)
    assert result.denominator == Decimal(1)
    assert result.support_n == 1
    assert result.provenance == (_provenance(),)
    assert result.mapping.source_fields == (
        "event.synthetic_numerator",
        "game.synthetic_denominator",
    )


def test_no_supported_samples_produce_no_numeric_value_or_provenance() -> None:
    sample = FeatureSample(
        feature_id="synthetic-feature",
        support_id="SYNTH-GAME-1",
        eligible=True,
        source_values={"event.synthetic_numerator": 0},
        provenance=_provenance(),
    )

    result = summarize_feature(_mapping(), [sample])

    assert result.numerator is None
    assert result.denominator is None
    assert result.support_n == 0
    assert result.provenance == ()


def test_support_n_counts_distinct_declared_support_units() -> None:
    first = FeatureSample(
        feature_id="synthetic-feature",
        support_id="SYNTH-GAME-1",
        eligible=True,
        source_values={"event.synthetic_numerator": 1, "game.synthetic_denominator": 2},
        provenance=_provenance(),
    )
    second = FeatureSample(
        feature_id="synthetic-feature",
        support_id="SYNTH-GAME-1",
        eligible=True,
        source_values={"event.synthetic_numerator": 2, "game.synthetic_denominator": 3},
        provenance=_provenance(),
    )

    result = summarize_feature(_mapping(), [second, first])

    assert result.numerator == Decimal(3)
    assert result.denominator == Decimal(5)
    assert result.support_n == 1
    assert result.provenance == (_provenance(),)


def test_mapping_must_name_its_numerator_and_denominator_source_fields() -> None:
    invalid = FeatureMapping(
        feature_id="synthetic-feature",
        source_fields=("event.value",),
        eligibility_rule="eligible synthetic rows",
        numerator_field="event.value",
        denominator_field="missing.denominator",
        support_unit="synthetic-row",
    )

    with pytest.raises(ValidationError, match="denominator_field"):
        summarize_feature(invalid, [])


def test_sample_must_match_the_feature_mapping() -> None:
    sample = FeatureSample(
        feature_id="different-feature",
        support_id="SYNTH-GAME-1",
        eligible=True,
        source_values={"event.synthetic_numerator": 1, "game.synthetic_denominator": 1},
        provenance=_provenance(),
    )

    with pytest.raises(ValidationError, match="feature_id"):
        summarize_feature(_mapping(), [sample])


def test_sample_rejects_source_fields_absent_from_its_feature_mapping() -> None:
    sample = FeatureSample(
        feature_id="synthetic-feature",
        support_id="SYNTH-GAME-1",
        eligible=True,
        source_values={
            "event.synthetic_numerator": 1,
            "game.synthetic_denominator": 1,
            "unsupported.field": 1,
        },
        provenance=_provenance(),
    )

    with pytest.raises(ValidationError, match="absent from the feature mapping"):
        summarize_feature(_mapping(), [sample])


def test_provenance_requires_a_sha256_and_source_event() -> None:
    with pytest.raises(ValidationError, match="dataset_sha256"):
        MetricProvenance(
            dataset_id="synthetic-dataset",
            dataset_sha256="not-a-hash",
            series_id="SYNTH-SERIES",
            game_id="SYNTH-GAME",
            session="1",
            event_ids=("SYNTH-EVENT",),
        )

    with pytest.raises(ValidationError, match="event_ids"):
        MetricProvenance(
            dataset_id="synthetic-dataset",
            dataset_sha256="a" * 64,
            series_id="SYNTH-SERIES",
            game_id="SYNTH-GAME",
            session="1",
            event_ids=(),
        )
