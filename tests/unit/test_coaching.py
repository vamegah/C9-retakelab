"""Fail-closed, context-qualified FR-39 coaching evaluation (CORE)."""

from dataclasses import replace
from decimal import Decimal

import pytest

from src.core.coaching import (
    FR39_RULES,
    INACTIVE_FR39_ACTIVATION,
    CoachingActivation,
    CoachingEvaluation,
    CoachingSample,
    evaluate_coaching,
)
from src.core.errors import ValidationError
from src.core.metric_provenance import MetricProvenance, SourceDigest
from src.core.team_metrics import TeamMapSample, TeamRoundSample


def _provenance(game_id: str = "SYNTH-GAME-1") -> MetricProvenance:
    # SYNTHETIC fixture fingerprint only; this is not an external source-file hash.
    return MetricProvenance(
        series_id="SYNTH-SERIES-1",
        game_id=game_id,
        session="1",
        event_ids=("SYNTH-EVENT-1",),
        source_digests=(SourceDigest("event_feed", "a" * 64),),
    )


def _map_samples(
    wins: int,
    maps: int,
    *,
    team_id: str = "SYNTH-TEAM-1",
    map_name: str = "SYNTH-MAP-1",
    competition: str | None = "SYNTH-EVENT-1",
    stage: str | None = "SYNTH-STAGE-1",
    patch: str | None = "SYNTH-PATCH-1",
    eligible: bool = True,
    provenance_game_id: str | None = None,
) -> tuple[TeamMapSample, ...]:
    return tuple(
        TeamMapSample(
            team_id=team_id,
            map_name=map_name,
            competition=competition,
            stage=stage,
            patch=patch,
            game_id=f"SYNTH-GAME-{index + 1}",
            won=index < wins,
            eligible=eligible,
            provenance=_provenance(
                f"SYNTH-GAME-{index + 1}" if provenance_game_id is None else provenance_game_id
            ),
        )
        for index in range(maps)
    )


def _round_samples(
    side: str,
    rounds_won: int,
    rounds: int,
    *,
    map_name: str | None = "SYNTH-MAP-1",
    competition: str | None = "SYNTH-EVENT-1",
    stage: str | None = "SYNTH-STAGE-1",
    patch: str | None = "SYNTH-PATCH-1",
    eligible: bool = True,
    completed: bool = True,
) -> tuple[TeamRoundSample, ...]:
    return tuple(
        TeamRoundSample(
            team_id="SYNTH-TEAM-1",
            side=side,
            map_name=map_name,
            competition=competition,
            stage=stage,
            patch=patch,
            game_id="SYNTH-GAME-1",
            round_id=f"SYNTH-ROUND-{index + 1}",
            won=index < rounds_won,
            completed=completed,
            eligible=eligible,
            provenance=_provenance(),
        )
        for index in range(rounds)
    )


def _synthetic_active_test_config() -> CoachingActivation:
    """Use visibly synthetic, in-memory audit fields only to exercise the active path."""
    return CoachingActivation.from_mapping(_synthetic_approved_config())


def _synthetic_approved_config() -> dict[str, object]:
    return {
        "schema_version": "1.0.0",
        "configuration_version": "SYNTHETIC-TEST-CONFIG-1",
        "status": "approved",
        "active": True,
        "approval": {
            "approved_by": "SYNTHETIC-TEST-ONLY",
            "approval_reference": "SYNTHETIC-TEST-ONLY",
            "approved_at": "2000-01-01T00:00:00Z",
        },
        "sample_size_policy": {
            "minimum_n": 30,
            "below_minimum": "LOW_CONFIDENCE",
            "definitive_recommendation_requires_n_at_least": 30,
        },
        "recommendation_policy": {
            "comparison_context_required": True,
            "source_provenance_required": True,
            "causal_claims_allowed": False,
        },
        "rules": [
            {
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
                "comparison_context": [
                    f"side={rule.side}" if field == "side" else field
                    for field in rule.context_fields
                ],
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
            for rule in FR39_RULES
        ],
    }


def _evaluate_synthetic(
    samples: tuple[CoachingSample, ...],
    *,
    activation: CoachingActivation | None = None,
) -> tuple[CoachingEvaluation, ...]:
    return evaluate_coaching(
        samples,
        activation=_synthetic_active_test_config() if activation is None else activation,
        dataset_id="SYNTHETIC-TEST-DATASET-1",
        dataset_sha256="b" * 64,
    )


def test_inactive_default_emits_no_coaching_even_for_matching_evidence() -> None:
    evaluations = evaluate_coaching(_map_samples(13, 30))

    assert INACTIVE_FR39_ACTIVATION.is_active is False
    assert evaluations == ()


def test_only_the_three_approved_in_principle_fr39_rules_are_defined() -> None:
    assert {rule.metric_id for rule in FR39_RULES} == {
        "map_win_rate",
        "attack_round_win_rate",
        "defense_round_win_rate",
    }
    assert {rule.threshold for rule in FR39_RULES} == {Decimal("0.45")}
    assert len(FR39_RULES) == 3


def test_map_rule_preserves_evidence_context_confidence_action_and_outcome() -> None:
    evaluations = _evaluate_synthetic(_map_samples(13, 30))

    assert len(evaluations) == 1
    result = evaluations[0]
    assert result.metric_id == "map_win_rate"
    assert result.dataset_id == "SYNTHETIC-TEST-DATASET-1"
    assert result.dataset_sha256 == "b" * 64
    assert result.approval.approved_by == "SYNTHETIC-TEST-ONLY"
    assert result.approval.approval_reference == "SYNTHETIC-TEST-ONLY"
    assert (result.numerator, result.denominator, result.n) == (13, 30, 30)
    assert result.value == Decimal("13") / Decimal("30")
    assert result.context == (
        ("team_id", "SYNTH-TEAM-1"),
        ("map", "SYNTH-MAP-1"),
        ("event", "SYNTH-EVENT-1"),
        ("stage", "SYNTH-STAGE-1"),
        ("patch", "SYNTH-PATCH-1"),
    )
    assert result.confidence == "sample_threshold_met"
    assert result.recommendation == "Review this same-context result with a coach."
    assert result.action == "Investigate map preparation."
    assert result.measurable_outcome == (
        "Later same-context map win rate and n; 45% is a review reference, "
        "not a promised target or causal effect."
    )
    assert {item.game_id for item in result.provenance} == {
        f"SYNTH-GAME-{index}" for index in range(1, 31)
    }
    assert all(item.event_ids == ("SYNTH-EVENT-1",) for item in result.provenance)
    assert "does not establish causation" in result.non_causal_note


@pytest.mark.parametrize("side", ["attacker", "defender"])
def test_round_rules_keep_attack_and_defense_context_separate(side: str) -> None:
    result = _evaluate_synthetic(_round_samples(side, 13, 30))[0]

    expected_metric = {
        "attacker": "attack_round_win_rate",
        "defender": "defense_round_win_rate",
    }
    assert result.metric_id == expected_metric[side]
    assert ("side", side) in result.context
    assert result.n == result.denominator == 30


def test_exact_threshold_is_not_a_weakness_because_comparison_is_strict() -> None:
    result = _evaluate_synthetic(_map_samples(18, 40))[0]

    assert result.value == Decimal("0.45")
    assert result.recommendation is None
    assert result.action is None
    assert result.measurable_outcome is None


def test_below_threshold_and_minimum_sample_boundary() -> None:
    insufficient = _evaluate_synthetic(_map_samples(12, 29))[0]
    sufficient = _evaluate_synthetic(_map_samples(13, 30))[0]

    assert insufficient.status == "INSUFFICIENT DATA"
    assert insufficient.confidence == "LOW_CONFIDENCE"
    assert insufficient.recommendation is None
    assert insufficient.action is None
    assert sufficient.status == "weakness_signal"
    assert sufficient.recommendation is not None


def test_missing_context_or_provenance_cannot_generate_coaching() -> None:
    missing_context = _evaluate_synthetic(_map_samples(13, 30, patch=None))[0]

    assert missing_context.status == "INSUFFICIENT DATA"
    assert missing_context.recommendation is None
    invalid_provenance = _map_samples(1, 1, provenance_game_id="SYNTH-MISMATCH")[0]
    with pytest.raises(ValidationError, match="provenance game_id"):
        _evaluate_synthetic((invalid_provenance,))


@pytest.mark.parametrize(
    ("sample", "message"),
    [
        (replace(_map_samples(1, 1)[0], won=1), "won"),
        (replace(_map_samples(1, 1)[0], eligible=1), "eligible"),
        (
            replace(_map_samples(1, 1)[0], provenance=_provenance("SYNTH-MISMATCH")),
            "provenance game_id",
        ),
        (replace(_map_samples(1, 1)[0], provenance=None), "valid MetricProvenance"),  # type: ignore[arg-type]
    ],
)
def test_inconsistent_metric_evidence_is_rejected(sample: TeamMapSample, message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        _evaluate_synthetic((sample,))


def test_ineligible_maps_and_incomplete_rounds_are_not_evaluated() -> None:
    assert _evaluate_synthetic(_map_samples(13, 30, eligible=False)) == ()
    assert _evaluate_synthetic(_round_samples("attacker", 13, 30, completed=False)) == ()


def test_active_path_requires_normalized_dataset_identity_and_hash() -> None:
    activation = _synthetic_active_test_config()

    with pytest.raises(ValidationError, match="dataset_id"):
        evaluate_coaching(
            _map_samples(13, 30),
            activation=activation,
            dataset_sha256="b" * 64,
        )
    with pytest.raises(ValidationError, match="dataset_sha256"):
        evaluate_coaching(
            _map_samples(13, 30),
            activation=activation,
            dataset_id="SYNTHETIC-TEST-DATASET-1",
            dataset_sha256="not-a-hash",
        )


@pytest.mark.parametrize(
    "approval",
    [
        None,
        {
            "approved_by": "[Authorized approver's verified full name]",
            "approval_reference": "SYNTHETIC-TEST-ONLY",
            "approved_at": "2000-01-01T00:00:00Z",
        },
        {
            "approved_by": "TBD",
            "approval_reference": "SYNTHETIC-TEST-ONLY",
            "approved_at": "2000-01-01T00:00:00Z",
        },
        {
            "approved_by": "SYNTHETIC-TEST-ONLY",
            "approval_reference": "SYNTHETIC-TEST-ONLY",
            "approved_at": "2000-01-01T00:00:00+00:00",
        },
    ],
)
def test_activation_requires_complete_non_placeholder_utc_audit_fields(
    approval: dict[str, object] | None,
) -> None:
    config = _synthetic_approved_config()
    config["approval"] = approval
    activation = CoachingActivation.from_mapping(config)

    assert activation.is_active is False
    assert evaluate_coaching(_map_samples(13, 30), activation=activation) == ()


def test_activation_rejects_a_partial_or_extended_candidate_contract() -> None:
    with pytest.raises(ValidationError, match="full approved-config contract"):
        CoachingActivation.from_mapping(
            {
                "status": "approved",
                "active": True,
                "approval": {
                    "approved_by": "SYNTHETIC-TEST-ONLY",
                    "approval_reference": "SYNTHETIC-TEST-ONLY",
                    "approved_at": "2000-01-01T00:00:00Z",
                },
            }
        )

    invalid_config = _synthetic_approved_config()
    invalid_config["rules"] = [*invalid_config["rules"], {"rule_id": "SYNTHETIC-EXTRA-RULE"}]
    with pytest.raises(ValidationError, match="exactly the three approved FR-39 rules"):
        CoachingActivation.from_mapping(invalid_config)
