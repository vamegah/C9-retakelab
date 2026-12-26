"""Generic, provenance-preserving feature evidence contracts (FR-33)."""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from math import isfinite
from typing import TypeAlias

from src.core.errors import ValidationError

NumericValue: TypeAlias = int | float | Decimal


@dataclass(frozen=True)
class FeatureMapping:
    feature_id: str
    source_fields: tuple[str, ...]
    eligibility_rule: str
    numerator_field: str
    denominator_field: str
    support_unit: str


@dataclass(frozen=True)
class MetricProvenance:
    dataset_id: str
    dataset_sha256: str
    series_id: str
    game_id: str
    session: str
    event_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        _validate_provenance(self)


@dataclass(frozen=True)
class FeatureSample:
    feature_id: str
    support_id: str
    eligible: bool
    source_values: Mapping[str, NumericValue | None]
    provenance: MetricProvenance


@dataclass(frozen=True)
class FeatureSummary:
    mapping: FeatureMapping
    numerator: Decimal | None
    denominator: Decimal | None
    support_n: int
    provenance: tuple[MetricProvenance, ...]


def _require_text(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value or value.strip() != value:
        raise ValidationError(f"{field_name}: must be non-empty text")


def _validate_mapping(mapping: FeatureMapping) -> None:
    _require_text(mapping.feature_id, "feature_id")
    _require_text(mapping.eligibility_rule, "eligibility_rule")
    _require_text(mapping.numerator_field, "numerator_field")
    _require_text(mapping.denominator_field, "denominator_field")
    _require_text(mapping.support_unit, "support_unit")
    if not mapping.source_fields:
        raise ValidationError("source_fields: at least one source field is required")
    for field in mapping.source_fields:
        _require_text(field, "source_fields")
    if len(set(mapping.source_fields)) != len(mapping.source_fields):
        raise ValidationError("source_fields: duplicate source fields are not allowed")
    if mapping.numerator_field not in mapping.source_fields:
        raise ValidationError("numerator_field: must be included in source_fields")
    if mapping.denominator_field not in mapping.source_fields:
        raise ValidationError("denominator_field: must be included in source_fields")


def _validate_provenance(provenance: MetricProvenance) -> None:
    _require_text(provenance.dataset_id, "dataset_id")
    if not isinstance(provenance.dataset_sha256, str) or not re.fullmatch(
        r"[0-9a-f]{64}", provenance.dataset_sha256
    ):
        raise ValidationError("dataset_sha256: must be a lowercase SHA-256 hex digest")
    _require_text(provenance.series_id, "series_id")
    _require_text(provenance.game_id, "game_id")
    _require_text(provenance.session, "session")
    if not provenance.event_ids or any(
        not isinstance(event_id, str) or not event_id or event_id.strip() != event_id
        for event_id in provenance.event_ids
    ):
        raise ValidationError("event_ids: at least one source event id is required")
    if len(set(provenance.event_ids)) != len(provenance.event_ids):
        raise ValidationError("event_ids: duplicate source event ids are not allowed")


def _decimal(value: NumericValue, field_name: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValidationError(f"{field_name}: must be a finite numeric value")
    if isinstance(value, float) and not isfinite(value):
        raise ValidationError(f"{field_name}: must be a finite numeric value")
    try:
        result = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValidationError(f"{field_name}: must be a finite numeric value") from exc
    if not result.is_finite():
        raise ValidationError(f"{field_name}: must be a finite numeric value")
    return result


def _provenance_sort_key(
    provenance: MetricProvenance,
) -> tuple[str, str, str, str, tuple[str, ...]]:
    return (
        provenance.dataset_id,
        provenance.series_id,
        provenance.game_id,
        provenance.session,
        provenance.event_ids,
    )


def summarize_feature(mapping: FeatureMapping, samples: Iterable[FeatureSample]) -> FeatureSummary:
    """Sum explicitly mapped eligible evidence without calculating an unspecified metric formula."""
    _validate_mapping(mapping)
    numerators: list[Decimal] = []
    denominators: list[Decimal] = []
    support_ids: set[str] = set()
    provenance: set[MetricProvenance] = set()

    for sample in samples:
        if sample.feature_id != mapping.feature_id:
            raise ValidationError("feature_id: sample does not match its field mapping")
        _require_text(sample.support_id, "support_id")
        if type(sample.eligible) is not bool:
            raise ValidationError("eligible: must be a boolean")
        _validate_provenance(sample.provenance)
        if not isinstance(sample.source_values, Mapping) or not all(
            isinstance(field, str) for field in sample.source_values
        ):
            raise ValidationError("source_values: must be a field-to-value mapping")
        unknown_fields = set(sample.source_values) - set(mapping.source_fields)
        if unknown_fields:
            raise ValidationError("source_values: contains fields absent from the feature mapping")
        raw_numerator = sample.source_values.get(mapping.numerator_field)
        raw_denominator = sample.source_values.get(mapping.denominator_field)
        if raw_numerator is not None:
            numerator = _decimal(raw_numerator, "numerator")
        else:
            numerator = None
        if raw_denominator is not None:
            denominator = _decimal(raw_denominator, "denominator")
        else:
            denominator = None
        if not sample.eligible or numerator is None or denominator is None:
            continue
        numerators.append(numerator)
        denominators.append(denominator)
        support_ids.add(sample.support_id)
        provenance.add(sample.provenance)

    if not numerators:
        return FeatureSummary(mapping, None, None, 0, ())
    return FeatureSummary(
        mapping=mapping,
        numerator=sum(numerators, start=Decimal(0)),
        denominator=sum(denominators, start=Decimal(0)),
        support_n=len(support_ids),
        provenance=tuple(sorted(provenance, key=_provenance_sort_key)),
    )
