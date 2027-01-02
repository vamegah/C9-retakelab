"""Contract checks for inactive, unapproved FR-39 threshold proposals."""

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

_ROOT = Path(__file__).parents[2]
_PROPOSAL = json.loads((_ROOT / "data" / "coaching_thresholds.json").read_text(encoding="utf-8"))
_SCHEMA = json.loads(
    (_ROOT / "data" / "coaching_thresholds.schema.json").read_text(encoding="utf-8")
)


def _candidate_status(rule: dict[str, Any], value: float | None, n: int) -> str:
    """Test-only preview of proposal boundaries; this is not application behavior."""
    if rule["status"] != "proposed_unapproved":
        return "not_proposed"
    if rule["support_status"] not in {
        "source_supported",
        "support_limited",
        "context_limited",
    }:
        return "unsupported_metric"
    if value is None:
        return "missing_data"
    minimum_n = rule["candidate_threshold"]["minimum_n"]
    if n < minimum_n:
        return "low_confidence"
    if _hypothetical_match(rule["candidate_threshold"], Decimal(str(value))):
        return "proposal_only_match"
    return "proposal_only_no_match"


def _hypothetical_match(threshold: dict[str, Any], value: Decimal) -> bool:
    candidate = Decimal(str(threshold["value"]))
    if threshold["operator"] == "less_than":
        return value < candidate
    if threshold["operator"] == "greater_than":
        return value > candidate
    raise AssertionError(f"unsupported proposal operator: {threshold['operator']}")


def test_proposal_and_schema_are_explicitly_inactive() -> None:
    assert _SCHEMA["$schema"].endswith("2020-12/schema")
    assert _SCHEMA["properties"]["status"]["const"] == "proposed_unapproved"
    assert _SCHEMA["properties"]["active"]["const"] is False
    assert _SCHEMA["properties"]["approval"]["type"] == "null"
    assert _PROPOSAL["schema_version"] == "1.0.0"
    assert _PROPOSAL["status"] == "proposed_unapproved"
    assert _PROPOSAL["active"] is False
    assert _PROPOSAL["approval"] is None
    assert _PROPOSAL["sample_size_policy"] == {
        "minimum_n": 30,
        "below_minimum": "LOW_CONFIDENCE",
        "definitive_recommendation_requires_n_at_least": 30,
    }
    assert _PROPOSAL["rules"]
    assert all(rule["status"] == "proposed_unapproved" for rule in _PROPOSAL["rules"])
    assert all(rule["source"] == "proposal" for rule in _PROPOSAL["rules"])
    assert _PROPOSAL["unavailable_proposals"]
    assert all(
        rule["status"] == "proposed_unapproved" for rule in _PROPOSAL["unavailable_proposals"]
    )


def test_proposal_instances_match_the_declared_schema_shape() -> None:
    assert set(_PROPOSAL) == set(_SCHEMA["required"])
    rule_schema = _SCHEMA["$defs"]["candidate_rule"]
    assert all(set(rule) == set(rule_schema["required"]) for rule in _PROPOSAL["rules"])
    no_candidate_schema = _SCHEMA["$defs"]["no_candidate_metric"]
    assert all(
        set(metric) == set(no_candidate_schema["required"])
        for metric in _PROPOSAL["metrics_without_candidate"]
    )
    threshold_schema = rule_schema["properties"]["candidate_threshold"]
    assert all(
        set(rule["candidate_threshold"]) == set(threshold_schema["required"])
        for rule in _PROPOSAL["rules"]
    )
    unavailable_schema = _SCHEMA["$defs"]["unavailable_proposal"]
    assert all(
        set(proposal) == set(unavailable_schema["required"])
        for proposal in _PROPOSAL["unavailable_proposals"]
    )
    assert all(
        set(proposal["candidate_threshold"])
        == set(unavailable_schema["properties"]["candidate_threshold"]["required"])
        for proposal in _PROPOSAL["unavailable_proposals"]
    )


def test_all_user_submitted_candidate_thresholds_are_preserved() -> None:
    expected = {
        "map_win_rate": ("less_than", Decimal("0.45")),
        "attack_round_win_rate": ("less_than", Decimal("0.45")),
        "defense_round_win_rate": ("less_than", Decimal("0.45")),
        "round_conversion_rate": ("less_than", Decimal("0.45")),
        "agent_win_rate": ("less_than", Decimal("0.45")),
        "pistol_round_win_rate": ("less_than", Decimal("0.40")),
        "eco_round_conversion": ("less_than", Decimal("0.15")),
        "anti_eco_conversion": ("less_than", Decimal("0.70")),
        "full_buy_conversion": ("less_than", Decimal("0.50")),
        "kd_ratio": ("less_than", Decimal("0.85")),
        "kill_participation": ("less_than", Decimal("0.15")),
        "assist_rate": ("less_than", Decimal("0.15")),
        "agent_selection_rate": ("greater_than", Decimal("0.60")),
        "plant_success_rate": ("less_than", Decimal("0.50")),
        "defuse_success_rate": ("less_than", Decimal("0.40")),
        "ability_selection_rate": ("less_than", Decimal("0.10")),
        "ability_usage_frequency": ("less_than", Decimal("1.0")),
        "ability_timing_outside_window_rate": ("greater_than", Decimal("0.30")),
        "ability_cast_outside_target_region_rate": ("greater_than", Decimal("0.30")),
        "ability_aim_error_rate": ("greater_than", Decimal("0.30")),
        "ability_velocity_outside_range_rate": ("greater_than", Decimal("0.30")),
    }
    candidates = _PROPOSAL["rules"] + _PROPOSAL["unavailable_proposals"]
    actual = {
        item["metric_id"]: (
            item["candidate_threshold"]["operator"],
            Decimal(str(item["candidate_threshold"]["value"])),
        )
        for item in candidates
    }

    assert len(candidates) == 21
    assert actual == expected


@pytest.mark.parametrize("rule_index", range(len(_PROPOSAL["rules"])))
def test_candidate_threshold_boundaries_are_strict_and_proposal_only(rule_index: int) -> None:
    rule = _PROPOSAL["rules"][rule_index]
    threshold = Decimal(str(rule["candidate_threshold"]["value"]))

    assert _candidate_status(rule, float(threshold - Decimal("0.001")), 30) == (
        "proposal_only_match"
    )
    assert _candidate_status(rule, float(threshold), 30) == "proposal_only_no_match"
    assert _candidate_status(rule, float(threshold + Decimal("0.001")), 30) == (
        "proposal_only_no_match"
    )


def test_all_user_proposed_threshold_operators_have_strict_boundaries() -> None:
    candidates = [rule["candidate_threshold"] for rule in _PROPOSAL["rules"]] + [
        proposal["candidate_threshold"] for proposal in _PROPOSAL["unavailable_proposals"]
    ]

    for candidate in candidates:
        threshold = Decimal(str(candidate["value"]))
        below = threshold - Decimal("0.001")
        above = threshold + Decimal("0.001")
        if candidate["operator"] == "less_than":
            assert _hypothetical_match(candidate, below)
            assert not _hypothetical_match(candidate, threshold)
            assert not _hypothetical_match(candidate, above)
        else:
            assert not _hypothetical_match(candidate, below)
            assert not _hypothetical_match(candidate, threshold)
            assert _hypothetical_match(candidate, above)


def test_missing_value_and_low_support_cannot_match_a_proposal() -> None:
    rule = _PROPOSAL["rules"][0]

    assert _candidate_status(rule, None, 100) == "missing_data"
    assert _candidate_status(rule, 0.40, 29) == "low_confidence"
    assert _candidate_status(rule, 0.40, 30) == "proposal_only_match"


def test_unavailable_and_unsupported_metrics_have_no_numeric_threshold() -> None:
    no_candidate = _PROPOSAL["metrics_without_candidate"]
    assert len(no_candidate) >= 1
    assert all(item["status"] in {"not_proposed", "unavailable"} for item in no_candidate)
    assert all("candidate_threshold" not in item for item in no_candidate)
    assert {item["metric_id"] for item in no_candidate} >= {
        "player_kills_total",
        "ability_join_diagnostics",
    }

    assert all(
        _candidate_status(proposal, 0.0, 100) == "unsupported_metric"
        for proposal in _PROPOSAL["unavailable_proposals"]
    )


def test_no_application_module_consumes_unapproved_threshold_file() -> None:
    source_files = (_ROOT / "src").rglob("*.py")

    assert all(
        "coaching_thresholds.json" not in path.read_text(encoding="utf-8") for path in source_files
    )
