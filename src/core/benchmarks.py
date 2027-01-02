"""Context-matched comparisons of source-backed metrics (FR-38)."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from itertools import combinations
from typing import Literal, TypeAlias

from src.core.errors import ValidationError
from src.core.metric_provenance import MetricProvenance, sort_provenance
from src.core.team_metrics import TeamMapSummary, TeamRoundSummary

BenchmarkEntityType: TypeAlias = Literal["team", "player", "competition"]
BenchmarkContext: TypeAlias = tuple[tuple[str, str], ...]
BenchmarkNumber: TypeAlias = int | float | Decimal

_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_COMPARISON_NOTE = (
    "Descriptive comparison only; it does not establish a performance pattern or imply causation."
)


@dataclass(frozen=True)
class BenchmarkEvidence:
    """One already-defined metric result with explicit context and support."""

    entity_type: BenchmarkEntityType
    entity_id: str
    metric_id: str
    metric_definition_id: str
    dataset_id: str
    dataset_sha256: str
    context: BenchmarkContext
    value: BenchmarkNumber
    n: int
    provenance: tuple[MetricProvenance, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.entity_type, str) or self.entity_type not in {
            "team",
            "player",
            "competition",
        }:
            raise ValidationError("entity_type: must be team, player, or competition")
        for field_name in (
            "entity_id",
            "metric_id",
            "metric_definition_id",
            "dataset_id",
        ):
            _require_text(getattr(self, field_name), field_name)
        if not isinstance(self.dataset_sha256, str) or not _SHA256.fullmatch(self.dataset_sha256):
            raise ValidationError("dataset_sha256: must be a lowercase SHA-256 digest")
        if not isinstance(self.context, tuple) or not self.context:
            raise ValidationError("context: at least one comparison dimension is required")
        dimensions: list[tuple[str, str]] = []
        for item in self.context:
            if not isinstance(item, tuple) or len(item) != 2:
                raise ValidationError("context: entries must be dimension/value pairs")
            dimension, value = item
            _require_text(dimension, "context dimension")
            _require_text(value, "context value")
            dimensions.append((dimension, value))
        if len({dimension for dimension, _ in dimensions}) != len(dimensions):
            raise ValidationError("context: duplicate dimensions are not allowed")
        object.__setattr__(self, "context", tuple(sorted(dimensions)))
        if type(self.n) is not int or self.n <= 0:
            raise ValidationError("n: must be a positive support count")
        object.__setattr__(self, "value", _decimal(self.value))
        if (
            not isinstance(self.provenance, tuple)
            or not self.provenance
            or any(not isinstance(item, MetricProvenance) for item in self.provenance)
        ):
            raise ValidationError("provenance: at least one metric provenance record is required")
        if len(set(self.provenance)) != len(self.provenance):
            raise ValidationError("provenance: duplicate records are not allowed")
        object.__setattr__(self, "provenance", sort_provenance(set(self.provenance)))


@dataclass(frozen=True)
class BenchmarkComparison:
    """A deterministic pairwise comparison; difference is left value minus right value."""

    left: BenchmarkEvidence
    right: BenchmarkEvidence
    difference: Decimal
    note: str = _COMPARISON_NOTE

    @property
    def context(self) -> BenchmarkContext:
        return self.left.context

    @property
    def left_n(self) -> int:
        return self.left.n

    @property
    def right_n(self) -> int:
        return self.right.n


def compare_benchmarks(
    evidence: Iterable[BenchmarkEvidence],
) -> tuple[BenchmarkComparison, ...]:
    """Pair evidence only when metric, dataset, entity type, and context all match.

    The function compares caller-supplied metric values; it does not define or
    normalize any metric formula, apply a confidence threshold, or infer causality.
    """
    groups: dict[
        tuple[str, str, str, str, str, BenchmarkContext],
        dict[str, BenchmarkEvidence],
    ] = {}
    for item in evidence:
        if not isinstance(item, BenchmarkEvidence):
            raise ValidationError("evidence: all entries must be BenchmarkEvidence")
        group_key = (
            item.entity_type,
            item.metric_id,
            item.metric_definition_id,
            item.dataset_id,
            item.dataset_sha256,
            item.context,
        )
        group = groups.setdefault(group_key, {})
        if item.entity_id in group:
            raise ValidationError("evidence: duplicate entity for the same metric and context")
        group[item.entity_id] = item

    comparisons: list[BenchmarkComparison] = []
    for benchmark_group_key in sorted(groups):
        entities = groups[benchmark_group_key]
        ordered = [entities[entity_id] for entity_id in sorted(entities)]
        for left, right in combinations(ordered, 2):
            if not isinstance(left.value, Decimal) or not isinstance(right.value, Decimal):
                raise ValidationError("evidence: values must be finite numeric values")
            comparisons.append(
                BenchmarkComparison(
                    left=left,
                    right=right,
                    difference=left.value - right.value,
                )
            )
    return tuple(comparisons)


def project_team_benchmark_evidence(
    summaries: Iterable[TeamMapSummary | TeamRoundSummary],
    *,
    dataset_id: str,
    dataset_sha256: str,
) -> tuple[BenchmarkEvidence, ...]:
    """Project supported FR-35 team summaries without deriving new metrics."""
    evidence: list[BenchmarkEvidence] = []
    for summary in summaries:
        if isinstance(summary, TeamMapSummary):
            metric_id = "team_map_win_rate"
            definition_id = "fr35.team_map_win_rate.v1"
            numerator = summary.wins
            denominator = summary.maps
            support_n = summary.n
            _require_text(summary.map_name, "map_name")
            context_values: tuple[tuple[str, str | None], ...] = (
                ("map", summary.map_name),
                ("competition", summary.competition),
                ("stage", summary.stage),
                ("patch", summary.patch),
            )
        elif isinstance(summary, TeamRoundSummary):
            if summary.side not in {"attacker", "defender"}:
                raise ValidationError("side: must be attacker or defender for FR-35 benchmarks")
            if summary.map_name is None:
                raise ValidationError("map_name: required for FR-35 benchmarks")
            _require_text(summary.map_name, "map_name")
            side_name = "attack" if summary.side == "attacker" else "defense"
            metric_id = f"team_{side_name}_round_win_rate"
            definition_id = "fr35.team_round_win_rate.v1"
            numerator = summary.rounds_won
            denominator = summary.rounds
            support_n = summary.n
            context_values = (
                ("map", summary.map_name),
                ("competition", summary.competition),
                ("stage", summary.stage),
                ("patch", summary.patch),
                ("side", summary.side),
            )
        else:
            raise ValidationError("summaries: only TeamMapSummary or TeamRoundSummary is supported")

        _require_text(summary.team_id, "team_id")
        if summary.map_name is not None:
            _require_text(summary.map_name, "map_name")
        if (
            type(numerator) is not int
            or numerator < 0
            or type(denominator) is not int
            or denominator < 0
            or numerator > denominator
        ):
            raise ValidationError(
                "numerator: must be a non-negative count no greater than denominator"
            )
        if denominator == 0:
            raise ValidationError("support: INSUFFICIENT DATA without a known result")
        if type(support_n) is not int or support_n != denominator:
            raise ValidationError("n: must equal the documented metric denominator")

        context = tuple(
            (dimension, value) for dimension, value in context_values if value is not None
        )
        evidence.append(
            BenchmarkEvidence(
                entity_type="team",
                entity_id=summary.team_id,
                metric_id=metric_id,
                metric_definition_id=definition_id,
                dataset_id=dataset_id,
                dataset_sha256=dataset_sha256,
                context=context,
                value=Decimal(numerator) / Decimal(denominator),
                n=support_n,
                provenance=summary.provenance,
            )
        )
    return tuple(evidence)


def _require_text(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value or value.strip() != value:
        raise ValidationError(f"{field_name}: must be non-empty text")


def _decimal(value: BenchmarkNumber) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValidationError("value: must be a finite numeric value")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValidationError("value: must be a finite numeric value") from exc
    if not result.is_finite():
        raise ValidationError("value: must be a finite numeric value")
    return result
