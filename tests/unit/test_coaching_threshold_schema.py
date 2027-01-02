"""Contract checks for the future approved FR-39 configuration schema."""

import json
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).parents[2]
_APPROVED_SCHEMA = json.loads(
    (_ROOT / "data" / "coaching_thresholds.approved.schema.json").read_text(encoding="utf-8")
)
_PROPOSAL = json.loads((_ROOT / "data" / "coaching_thresholds.json").read_text(encoding="utf-8"))
_PROPOSAL_SCHEMA = json.loads(
    (_ROOT / "data" / "coaching_thresholds.schema.json").read_text(encoding="utf-8")
)


def _properties(schema: dict[str, Any]) -> dict[str, Any]:
    return schema["properties"]


def test_approved_schema_requires_versioned_and_auditable_activation() -> None:
    properties = _properties(_APPROVED_SCHEMA)

    assert _APPROVED_SCHEMA["$schema"].endswith("2020-12/schema")
    assert set(_APPROVED_SCHEMA["required"]) == {
        "schema_version",
        "configuration_version",
        "status",
        "active",
        "approval",
        "sample_size_policy",
        "recommendation_policy",
        "rules",
    }
    assert properties["schema_version"]["const"] == "1.0.0"
    assert properties["configuration_version"] == {"type": "string", "minLength": 1}
    assert properties["status"]["const"] == "approved"
    assert properties["active"]["const"] is True

    approval = _APPROVED_SCHEMA["$defs"]["approval"]
    assert approval["additionalProperties"] is False
    assert set(approval["required"]) == {
        "approved_by",
        "approved_at",
        "approval_reference",
    }
    assert approval["properties"]["approved_at"] == {
        "type": "string",
        "format": "date-time",
        "pattern": "Z$",
    }


def test_approved_schema_fixes_sample_and_recommendation_safeguards() -> None:
    sample_policy = _APPROVED_SCHEMA["$defs"]["sample_size_policy"]["properties"]
    assert sample_policy["minimum_n"]["const"] == 30
    assert sample_policy["below_minimum"]["const"] == "LOW_CONFIDENCE"
    assert sample_policy["definitive_recommendation_requires_n_at_least"]["const"] == 30

    recommendation_policy = _APPROVED_SCHEMA["$defs"]["recommendation_policy"]["properties"]
    assert recommendation_policy["comparison_context_required"]["const"] is True
    assert recommendation_policy["source_provenance_required"]["const"] is True
    assert recommendation_policy["causal_claims_allowed"]["const"] is False


def test_approved_rule_requires_supported_metric_context_action_and_outcome() -> None:
    rule = _APPROVED_SCHEMA["$defs"]["coaching_rule"]
    required = set(rule["required"])

    assert rule["additionalProperties"] is False
    assert {
        "requirement_id",
        "metric_id",
        "source_fields",
        "formula",
        "numerator",
        "denominator",
        "eligibility",
        "support_unit",
        "comparison_context",
        "support_status",
        "direction",
        "threshold",
        "action",
        "measurable_outcome",
    } <= required
    assert rule["properties"]["support_status"]["const"] == "source_supported"
    assert rule["properties"]["comparison_context"]["minItems"] == 1
    assert rule["properties"]["comparison_context"]["uniqueItems"] is True
    assert rule["properties"]["direction"]["enum"] == [
        "weakness",
        "opportunity",
        "concentration",
    ]


def test_threshold_values_are_configurable_but_sample_floor_is_fixed() -> None:
    threshold = _APPROVED_SCHEMA["$defs"]["threshold"]
    properties = threshold["properties"]

    assert threshold["additionalProperties"] is False
    assert properties["operator"]["enum"] == ["<", ">"]
    assert properties["value"] == {"type": "number"}
    assert properties["minimum_sample_size"]["const"] == 30


def test_candidate_proposal_remains_inactive_and_unapproved() -> None:
    assert _PROPOSAL["status"] == "proposed_unapproved"
    assert _PROPOSAL["active"] is False
    assert _PROPOSAL["approval"] is None
    assert _PROPOSAL_SCHEMA["properties"]["active"]["const"] is False
    assert _PROPOSAL_SCHEMA["properties"]["approval"]["type"] == "null"
    assert not (_ROOT / "data" / "coaching_thresholds.approved.json").exists()
