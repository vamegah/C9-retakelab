"""Fail-closed, provenance-backed coaching evaluation for FR-39."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal, TypeAlias

from src.core.errors import ValidationError
from src.core.metric_provenance import MetricProvenance
from src.core.team_metrics import (
    TeamMapSample,
    TeamMapSummary,
    TeamRoundSample,
    TeamRoundSummary,
    summarize_team_map_results,
    summarize_team_round_results,
)

CoachingContext: TypeAlias = tuple[tuple[str, str | None], ...]
CoachingSample: TypeAlias = TeamMapSample | TeamRoundSample
CoachingSummary: TypeAlias = TeamMapSummary | TeamRoundSummary
CoachingConfidence: TypeAlias = Literal["LOW_CONFIDENCE", "sample_threshold_met"]
CoachingStatus: TypeAlias = Literal["INSUFFICIENT DATA", "weakness_signal", "no_weakness_signal"]

_NON_CAUSAL_NOTE = "Correlational association only; this does not establish causation."
_RECOMMENDATION = "Review this same-context result with a coach."
_PLACEHOLDER_VALUES = frozenset({"tbd", "todo", "unknown", "n/a", "none", "placeholder", "example"})
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")


@dataclass(frozen=True)
class CoachingRule:
    rule_id: str
    requirement_id: str
    metric_id: str
    threshold: Decimal
    formula: str
    numerator_definition: str
    denominator_definition: str
    support_unit: str
    context_fields: tuple[str, ...]
    source_fields: tuple[str, ...]
    eligibility: str
    action: str
    measurable_outcome: str
    summary_kind: Literal["map", "round"]
    side: Literal["attacker", "defender"] | None = None


FR39_RULES = (
    CoachingRule(
        rule_id="proposal-fr35-map-win-rate-v1",
        requirement_id="FR-35",
        metric_id="map_win_rate",
        threshold=Decimal("0.45"),
        formula="eligible map wins / eligible maps with known winner",
        numerator_definition="eligible maps won by the team",
        denominator_definition="eligible maps with known winner; n is the denominator",
        support_unit="eligible maps",
        context_fields=("team_id", "map", "event", "stage", "patch"),
        source_fields=(
            "meta/games.csv:team1_id,team2_id,winner_team_id,map",
            "seriesState.games[].teams[].id,won",
        ),
        eligibility="session_valid, finished/complete state, known team/map/winner",
        action="Investigate map preparation.",
        measurable_outcome=(
            "Later same-context map win rate and n; 45% is a review reference, "
            "not a promised target or causal effect."
        ),
        summary_kind="map",
    ),
    CoachingRule(
        rule_id="proposal-fr35-attack-round-rate-v1",
        requirement_id="FR-35",
        metric_id="attack_round_win_rate",
        threshold=Decimal("0.45"),
        formula="attacker rounds won / completed eligible attacker rounds with known outcome",
        numerator_definition="completed eligible attacker rounds won by the team",
        denominator_definition=(
            "completed eligible attacker rounds with known outcome; n is that denominator"
        ),
        support_unit="completed eligible attacker rounds",
        context_fields=("team_id", "map", "event", "stage", "patch", "side"),
        source_fields=(
            "seriesState.games[].rounds[].teams[].id,side,won",
            "meta/games.csv:session_valid,finished",
        ),
        eligibility="eligible complete game/round; attacker side and result known",
        action="Review attack-side execution and site strategy.",
        measurable_outcome="Later same-context attack win rate and n.",
        summary_kind="round",
        side="attacker",
    ),
    CoachingRule(
        rule_id="proposal-fr35-defense-round-rate-v1",
        requirement_id="FR-35",
        metric_id="defense_round_win_rate",
        threshold=Decimal("0.45"),
        formula="defender rounds won / completed eligible defender rounds with known outcome",
        numerator_definition="completed eligible defender rounds won by the team",
        denominator_definition=(
            "completed eligible defender rounds with known outcome; n is that denominator"
        ),
        support_unit="completed eligible defender rounds",
        context_fields=("team_id", "map", "event", "stage", "patch", "side"),
        source_fields=(
            "seriesState.games[].rounds[].teams[].id,side,won",
            "meta/games.csv:session_valid,finished",
        ),
        eligibility="eligible complete game/round; defender side and result known",
        action="Review defensive setups, rotations, and site holds.",
        measurable_outcome="Later same-context defense win rate and n.",
        summary_kind="round",
        side="defender",
    ),
)


@dataclass(frozen=True)
class ApprovalAudit:
    approved_by: str
    approval_reference: str
    approved_at: str

    def __post_init__(self) -> None:
        if not _valid_audit_text(self.approved_by) or not _valid_audit_text(
            self.approval_reference
        ):
            raise ValidationError("approval: approver and reference must be non-placeholder text")
        if not isinstance(self.approved_at, str) or not self.approved_at.endswith("Z"):
            raise ValidationError("approved_at: must be a verified UTC timestamp ending in Z")
        try:
            parsed = datetime.fromisoformat(self.approved_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValidationError("approved_at: must be a valid UTC timestamp") from exc
        if parsed.utcoffset() != timezone.utc.utcoffset(parsed):
            raise ValidationError("approved_at: must be a UTC timestamp")


@dataclass(frozen=True)
class CoachingActivation:
    configuration_version: str
    status: str
    active: bool
    approval: ApprovalAudit | None
    _approved_contract_valid: bool = field(default=False, init=False, repr=False)

    @property
    def is_active(self) -> bool:
        return (
            self._approved_contract_valid
            and _valid_audit_text(self.configuration_version)
            and self.status == "approved"
            and self.active is True
            and isinstance(self.approval, ApprovalAudit)
        )

    @classmethod
    def from_mapping(cls, value: Mapping[str, object]) -> CoachingActivation:
        required_fields = {
            "schema_version",
            "configuration_version",
            "status",
            "active",
            "approval",
            "sample_size_policy",
            "recommendation_policy",
            "rules",
        }
        if not isinstance(value, Mapping) or set(value) != required_fields:
            raise ValidationError("coaching activation: full approved-config contract is required")
        if value["schema_version"] != "1.0.0":
            raise ValidationError("coaching activation: unsupported schema_version")
        configuration_version = value["configuration_version"]
        status = value["status"]
        active = value["active"]
        if not isinstance(configuration_version, str) or not _valid_audit_text(
            configuration_version
        ):
            raise ValidationError("configuration_version: non-placeholder text is required")
        if (
            not isinstance(status, str)
            or status != "approved"
            or type(active) is not bool
            or not active
        ):
            raise ValidationError("coaching activation: only an approved active config is accepted")

        sample_policy = {
            "minimum_n": 30,
            "below_minimum": "LOW_CONFIDENCE",
            "definitive_recommendation_requires_n_at_least": 30,
        }
        recommendation_policy = {
            "comparison_context_required": True,
            "source_provenance_required": True,
            "causal_claims_allowed": False,
        }
        if value["sample_size_policy"] != sample_policy:
            raise ValidationError("sample_size_policy: does not match the approved contract")
        if value["recommendation_policy"] != recommendation_policy:
            raise ValidationError("recommendation_policy: does not match the approved contract")
        if not _valid_approved_rule_set(value["rules"]):
            raise ValidationError("rules: must contain exactly the three approved FR-39 rules")

        approval = _approval_from_mapping(value["approval"])
        activation = cls(
            configuration_version=configuration_version,
            status=status,
            active=active,
            approval=approval,
        )
        object.__setattr__(activation, "_approved_contract_valid", True)
        return activation


def _approval_from_mapping(value: object) -> ApprovalAudit | None:
    required_fields = {"approved_by", "approval_reference", "approved_at"}
    if not isinstance(value, Mapping) or set(value) != required_fields:
        return None
    approved_by = value["approved_by"]
    approval_reference = value["approval_reference"]
    approved_at = value["approved_at"]
    if not all(isinstance(item, str) for item in (approved_by, approval_reference, approved_at)):
        return None
    try:
        return ApprovalAudit(
            approved_by=approved_by,
            approval_reference=approval_reference,
            approved_at=approved_at,
        )
    except ValidationError:
        return None


def _valid_approved_rule_set(value: object) -> bool:
    if not isinstance(value, list) or len(value) != len(FR39_RULES):
        return False
    expected_rules = {rule.rule_id: _approved_rule_mapping(rule) for rule in FR39_RULES}
    seen: set[str] = set()
    for raw_rule in value:
        if not isinstance(raw_rule, Mapping):
            return False
        rule_id = raw_rule.get("rule_id")
        if not isinstance(rule_id, str) or rule_id not in expected_rules or rule_id in seen:
            return False
        if dict(raw_rule) != expected_rules[rule_id]:
            return False
        seen.add(rule_id)
    return seen == set(expected_rules)


def _approved_rule_mapping(rule: CoachingRule) -> dict[str, object]:
    comparison_context = [
        f"side={rule.side}" if field_name == "side" else field_name
        for field_name in rule.context_fields
    ]
    return {
        "rule_id": rule.rule_id,
        "requirement_id": rule.requirement_id,
        "metric_id": rule.metric_id,
        "entity_type": "team",
        "source_fields": list(rule.source_fields),
        "formula": rule.formula,
        "numerator": rule.numerator_definition,
        "denominator": rule.denominator_definition,
        "eligibility": rule.eligibility,
        "support_unit": rule.support_unit,
        "comparison_context": comparison_context,
        "support_status": "source_supported",
        "direction": "weakness",
        "threshold": {
            "operator": "<",
            "value": float(rule.threshold),
            "minimum_sample_size": 30,
        },
        "action": rule.action,
        "measurable_outcome": rule.measurable_outcome,
    }


INACTIVE_FR39_ACTIVATION = CoachingActivation(
    configuration_version="",
    status="proposed_unapproved",
    active=False,
    approval=None,
)


@dataclass(frozen=True)
class CoachingEvaluation:
    rule_id: str
    metric_id: str
    team_id: str
    approval: ApprovalAudit
    dataset_id: str
    dataset_sha256: str
    numerator: int
    denominator: int
    n: int
    value: Decimal | None
    context: CoachingContext
    provenance: tuple[MetricProvenance, ...]
    source_fields: tuple[str, ...]
    numerator_definition: str
    denominator_definition: str
    eligibility: str
    confidence: CoachingConfidence
    status: CoachingStatus
    recommendation: str | None
    action: str | None
    measurable_outcome: str | None
    non_causal_note: str = _NON_CAUSAL_NOTE


def evaluate_coaching(
    samples: Iterable[CoachingSample],
    *,
    activation: CoachingActivation = INACTIVE_FR39_ACTIVATION,
    dataset_id: str | None = None,
    dataset_sha256: str | None = None,
) -> tuple[CoachingEvaluation, ...]:
    """Evaluate only the three FR-39 rules after complete audit-gated activation."""
    if not isinstance(activation, CoachingActivation):
        raise ValidationError("activation: must be a CoachingActivation")
    if not activation.is_active or not isinstance(activation.approval, ApprovalAudit):
        return ()
    approval = activation.approval
    dataset_id = _verified_dataset_id(dataset_id)
    if not isinstance(dataset_sha256, str) or not _SHA256.fullmatch(dataset_sha256):
        raise ValidationError("dataset_sha256: a verified normalized dataset hash is required")

    summaries = _summarize_samples(samples)
    results: list[CoachingEvaluation] = []
    seen: set[tuple[str, str, CoachingContext]] = set()
    for summary in summaries:
        rule = _rule_for_summary(summary)
        team_id, numerator, denominator, n, context, provenance = _evidence(summary, rule)
        key = (rule.rule_id, team_id, context)
        if key in seen:
            raise ValidationError("evidence: duplicate team and context for a coaching rule")
        seen.add(key)

        missing_context = any(not _valid_context_text(value) for _, value in context)
        provenance_valid = bool(provenance) and all(
            isinstance(item, MetricProvenance) for item in provenance
        )
        support_valid = denominator > 0 and n >= 30 and not missing_context and provenance_valid
        value = Decimal(numerator) / Decimal(denominator) if support_valid else None
        if not support_valid:
            results.append(
                _evaluation(
                    rule,
                    team_id,
                    approval,
                    dataset_id,
                    dataset_sha256,
                    numerator,
                    denominator,
                    n,
                    None,
                    context,
                    provenance,
                    confidence="LOW_CONFIDENCE",
                    status="INSUFFICIENT DATA",
                )
            )
            continue

        if value is not None and value < rule.threshold:
            results.append(
                _evaluation(
                    rule,
                    team_id,
                    approval,
                    dataset_id,
                    dataset_sha256,
                    numerator,
                    denominator,
                    n,
                    value,
                    context,
                    provenance,
                    confidence="sample_threshold_met",
                    status="weakness_signal",
                    recommendation=_RECOMMENDATION,
                    action=rule.action,
                    measurable_outcome=rule.measurable_outcome,
                )
            )
        else:
            results.append(
                _evaluation(
                    rule,
                    team_id,
                    approval,
                    dataset_id,
                    dataset_sha256,
                    numerator,
                    denominator,
                    n,
                    value,
                    context,
                    provenance,
                    confidence="sample_threshold_met",
                    status="no_weakness_signal",
                )
            )
    return tuple(results)


def _summarize_samples(samples: Iterable[CoachingSample]) -> tuple[CoachingSummary, ...]:
    map_samples: list[TeamMapSample] = []
    round_samples: list[TeamRoundSample] = []
    for sample in samples:
        if isinstance(sample, TeamMapSample):
            map_samples.append(sample)
        elif isinstance(sample, TeamRoundSample):
            round_samples.append(sample)
        else:
            raise ValidationError("samples: only supported eligible map/round samples are accepted")
    return (*summarize_team_map_results(map_samples), *summarize_team_round_results(round_samples))


def _rule_for_summary(summary: CoachingSummary) -> CoachingRule:
    if isinstance(summary, TeamMapSummary):
        return FR39_RULES[0]
    if isinstance(summary, TeamRoundSummary):
        if summary.side == "attacker":
            return FR39_RULES[1]
        if summary.side == "defender":
            return FR39_RULES[2]
        raise ValidationError("side: must be attacker or defender for FR-39 coaching")
    raise ValidationError("summary: must be a supported team map or round summary")


def _evidence(
    summary: CoachingSummary, rule: CoachingRule
) -> tuple[str, int, int, int, CoachingContext, tuple[MetricProvenance, ...]]:
    if rule.summary_kind == "map" and isinstance(summary, TeamMapSummary):
        numerator = summary.wins
        denominator = summary.maps
        context_values = {
            "team_id": summary.team_id,
            "map": summary.map_name,
            "event": summary.competition,
            "stage": summary.stage,
            "patch": summary.patch,
        }
    elif rule.summary_kind == "round" and isinstance(summary, TeamRoundSummary):
        if summary.side != rule.side:
            raise ValidationError("side: round summary does not match the coaching rule")
        numerator = summary.rounds_won
        denominator = summary.rounds
        context_values = {
            "team_id": summary.team_id,
            "map": summary.map_name,
            "event": summary.competition,
            "stage": summary.stage,
            "patch": summary.patch,
            "side": summary.side,
        }
    else:
        raise ValidationError("summary: metric does not match the coaching rule")

    if not isinstance(summary.team_id, str):
        raise ValidationError("team_id: must be text")
    for field_name, number in (("numerator", numerator), ("denominator", denominator)):
        if type(number) is not int or number < 0:
            raise ValidationError(f"{field_name}: must be a non-negative integer")
    if numerator > denominator:
        raise ValidationError("numerator: cannot exceed the denominator")
    if type(summary.n) is not int or summary.n != denominator:
        raise ValidationError("n: must equal the documented metric denominator")
    if type(summary.missing_result_n) is not int or summary.missing_result_n < 0:
        raise ValidationError("missing_result_n: must be a non-negative integer")

    context = tuple((name, context_values.get(name)) for name in rule.context_fields)
    provenance = summary.provenance
    if not isinstance(provenance, tuple):
        raise ValidationError("provenance: must be a tuple of source evidence")
    return summary.team_id, numerator, denominator, summary.n, context, provenance


def _evaluation(
    rule: CoachingRule,
    team_id: str,
    approval: ApprovalAudit,
    dataset_id: str,
    dataset_sha256: str,
    numerator: int,
    denominator: int,
    n: int,
    value: Decimal | None,
    context: CoachingContext,
    provenance: tuple[MetricProvenance, ...],
    *,
    confidence: CoachingConfidence,
    status: CoachingStatus,
    recommendation: str | None = None,
    action: str | None = None,
    measurable_outcome: str | None = None,
) -> CoachingEvaluation:
    return CoachingEvaluation(
        rule_id=rule.rule_id,
        metric_id=rule.metric_id,
        team_id=team_id,
        approval=approval,
        dataset_id=dataset_id,
        dataset_sha256=dataset_sha256,
        numerator=numerator,
        denominator=denominator,
        n=n,
        value=value,
        context=context,
        provenance=provenance,
        source_fields=rule.source_fields,
        numerator_definition=rule.numerator_definition,
        denominator_definition=rule.denominator_definition,
        eligibility=rule.eligibility,
        confidence=confidence,
        status=status,
        recommendation=recommendation,
        action=action,
        measurable_outcome=measurable_outcome,
    )


def _valid_audit_text(value: object) -> bool:
    return (
        isinstance(value, str)
        and bool(value)
        and value.strip() == value
        and not (value.startswith("[") and value.endswith("]"))
        and not (value.startswith("<") and value.endswith(">"))
        and value.casefold() not in _PLACEHOLDER_VALUES
    )


def _valid_context_text(value: object) -> bool:
    return (
        isinstance(value, str)
        and bool(value)
        and value.strip() == value
        and not (value.startswith("[") and value.endswith("]"))
        and not (value.startswith("<") and value.endswith(">"))
        and value.casefold() not in _PLACEHOLDER_VALUES
    )


def _verified_dataset_id(value: object) -> str:
    if not isinstance(value, str) or not _valid_context_text(value):
        raise ValidationError("dataset_id: a verified normalized dataset identity is required")
    return value
