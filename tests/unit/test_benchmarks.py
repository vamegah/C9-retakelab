"""Contextual, support-labeled benchmark comparisons (FR-38)."""

from dataclasses import replace
from decimal import Decimal

import pytest

from src.core.benchmarks import (
    BenchmarkEvidence,
    compare_benchmarks,
    project_team_benchmark_evidence,
)
from src.core.errors import ValidationError
from src.core.metric_provenance import MetricProvenance, SourceDigest
from src.core.team_metrics import TeamMapSummary, TeamRoundSummary


def _evidence(
    entity_type: str,
    entity_id: str,
    value: int | float | Decimal,
    *,
    n: int = 40,
    context: tuple[tuple[str, str], ...] = (("map", "SYNTH-MAP-1"),),
    metric_id: str = "SYNTH-METRIC",
    metric_definition_id: str = "SYNTH-DEFINITION-1",
    dataset_id: str = "SYNTHETIC-SYNTH-DATASET-1",
    dataset_sha256: str = "a" * 64,
) -> BenchmarkEvidence:
    return BenchmarkEvidence(
        entity_type=entity_type,  # type: ignore[arg-type]
        entity_id=entity_id,
        metric_id=metric_id,
        metric_definition_id=metric_definition_id,
        dataset_id=dataset_id,
        dataset_sha256=dataset_sha256,
        context=context,
        value=value,
        n=n,
        provenance=(
            MetricProvenance(
                series_id="SYNTH-SERIES-1",
                game_id=f"SYNTH-GAME-{entity_id}",
                session="1",
                event_ids=(f"SYNTH-EVENT-{entity_id}",),
                source_digests=(SourceDigest("event_feed", "b" * 64),),
            ),
        ),
    )


def _metric_provenance(suffix: str) -> MetricProvenance:
    return MetricProvenance(
        series_id="SYNTH-SERIES-1",
        game_id=f"SYNTH-GAME-{suffix}",
        session="1",
        event_ids=(f"SYNTH-EVENT-{suffix}",),
        source_digests=(SourceDigest("event_feed", "b" * 64),),
    )


def _team_map_summary(
    team_id: str,
    *,
    wins: int = 18,
    maps: int = 30,
    competition: str | None = "SYNTH-COMPETITION-1",
    stage: str | None = "SYNTH-STAGE-1",
    patch: str | None = "SYNTH-PATCH-1",
) -> TeamMapSummary:
    return TeamMapSummary(
        team_id=team_id,
        map_name="SYNTH-MAP-1",
        competition=competition,
        stage=stage,
        patch=patch,
        wins=wins,
        maps=maps,
        n=maps,
        missing_result_n=0,
        provenance=(_metric_provenance(team_id),),
    )


def _team_round_summary(team_id: str, side: str = "attacker") -> TeamRoundSummary:
    return TeamRoundSummary(
        team_id=team_id,
        side=side,
        map_name="SYNTH-MAP-1",
        competition="SYNTH-COMPETITION-1",
        stage="SYNTH-STAGE-1",
        patch="SYNTH-PATCH-1",
        rounds_won=18,
        rounds=40,
        n=40,
        missing_result_n=2,
        provenance=(_metric_provenance(team_id),),
    )


@pytest.mark.parametrize("entity_type", ["team", "player", "competition"])
def test_comparison_supports_each_entity_level_with_context_n_and_provenance(
    entity_type: str,
) -> None:
    comparisons = compare_benchmarks(
        [
            _evidence(entity_type, "SYNTH-ENTITY-A", 0.75, n=40),
            _evidence(entity_type, "SYNTH-ENTITY-B", 0.50, n=12),
        ]
    )

    assert len(comparisons) == 1
    result = comparisons[0]
    assert result.left.entity_id == "SYNTH-ENTITY-A"
    assert result.right.entity_id == "SYNTH-ENTITY-B"
    assert (result.left_n, result.right_n) == (40, 12)
    assert result.difference == Decimal("0.25")
    assert result.context == (("map", "SYNTH-MAP-1"),)
    assert result.left.dataset_id == result.right.dataset_id == "SYNTHETIC-SYNTH-DATASET-1"
    assert result.left.provenance[0].event_ids == ("SYNTH-EVENT-SYNTH-ENTITY-A",)
    assert "does not establish a performance pattern" in result.note
    assert "imply causation" in result.note


def test_comparisons_require_matching_metric_definition_dataset_and_context() -> None:
    baseline = _evidence("team", "SYNTH-TEAM-A", 1)
    matching = _evidence("team", "SYNTH-TEAM-B", 2)
    other_metric = _evidence("team", "SYNTH-TEAM-C", 3, metric_id="SYNTH-OTHER-METRIC")
    other_definition = _evidence(
        "team", "SYNTH-TEAM-D", 4, metric_definition_id="SYNTH-DEFINITION-2"
    )
    other_dataset = _evidence("team", "SYNTH-TEAM-E", 5, dataset_id="SYNTH-DATASET-2")
    other_hash = _evidence("team", "SYNTH-TEAM-F", 6, dataset_sha256="c" * 64)
    other_context = _evidence("team", "SYNTH-TEAM-G", 7, context=(("map", "SYNTH-MAP-2"),))
    different_entity_type = _evidence("player", "SYNTH-PLAYER-A", 8)

    results = compare_benchmarks(
        [
            baseline,
            matching,
            other_metric,
            other_definition,
            other_dataset,
            other_hash,
            other_context,
            different_entity_type,
        ]
    )

    assert [(item.left.entity_id, item.right.entity_id) for item in results] == [
        ("SYNTH-TEAM-A", "SYNTH-TEAM-B")
    ]


def test_multiple_matching_entities_produce_stable_pairwise_comparisons() -> None:
    evidence = [
        _evidence("competition", "SYNTH-COMP-C", 3),
        _evidence("competition", "SYNTH-COMP-A", 1),
        _evidence("competition", "SYNTH-COMP-B", 2),
    ]

    comparisons = compare_benchmarks(evidence)

    assert [(item.left.entity_id, item.right.entity_id) for item in comparisons] == [
        ("SYNTH-COMP-A", "SYNTH-COMP-B"),
        ("SYNTH-COMP-A", "SYNTH-COMP-C"),
        ("SYNTH-COMP-B", "SYNTH-COMP-C"),
    ]


def test_duplicate_entity_in_same_comparison_group_is_rejected() -> None:
    evidence = _evidence("team", "SYNTH-TEAM-A", 1)

    with pytest.raises(ValidationError, match="duplicate entity"):
        compare_benchmarks([evidence, evidence])


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("entity_type", "agent", "entity_type"),
        ("entity_type", ["team"], "entity_type"),
        ("entity_id", " ", "entity_id"),
        ("dataset_sha256", "not-a-hash", "dataset_sha256"),
        ("context", (), "context"),
        ("context", (("map", "SYNTH-MAP-1"), ("map", "SYNTH-MAP-2")), "duplicate"),
        ("n", 0, "n"),
        ("n", True, "n"),
        ("value", float("nan"), "finite"),
        ("value", float("inf"), "finite"),
        ("value", True, "finite"),
        ("provenance", (), "provenance"),
    ],
)
def test_invalid_benchmark_evidence_is_rejected(field: str, value: object, message: str) -> None:
    evidence = _evidence("team", "SYNTH-TEAM-A", 1)

    with pytest.raises(ValidationError, match=message):
        replace(evidence, **{field: value})


def test_missing_pairs_return_no_comparisons() -> None:
    assert compare_benchmarks([]) == ()
    assert compare_benchmarks([_evidence("team", "SYNTH-TEAM-A", 1)]) == ()


def test_team_summaries_project_to_contextual_benchmark_evidence() -> None:
    evidence = project_team_benchmark_evidence(
        [
            _team_map_summary("SYNTH-TEAM-A"),
            _team_round_summary("SYNTH-TEAM-A", "attacker"),
            _team_round_summary("SYNTH-TEAM-A", "defender"),
        ],
        dataset_id="SYNTHETIC-NORMALIZED-DATASET-1",
        dataset_sha256="c" * 64,
    )

    assert [item.metric_id for item in evidence] == [
        "team_map_win_rate",
        "team_attack_round_win_rate",
        "team_defense_round_win_rate",
    ]
    assert [item.value for item in evidence] == [
        Decimal("0.6"),
        Decimal("0.45"),
        Decimal("0.45"),
    ]
    assert [item.n for item in evidence] == [30, 40, 40]
    assert evidence[0].context == (
        ("competition", "SYNTH-COMPETITION-1"),
        ("map", "SYNTH-MAP-1"),
        ("patch", "SYNTH-PATCH-1"),
        ("stage", "SYNTH-STAGE-1"),
    )
    assert evidence[1].context != evidence[2].context
    assert evidence[0].provenance == (_metric_provenance("SYNTH-TEAM-A"),)
    assert {item.dataset_sha256 for item in evidence} == {"c" * 64}


def test_team_map_projection_compares_only_matching_context_and_preserves_each_n() -> None:
    evidence = project_team_benchmark_evidence(
        [
            _team_map_summary("SYNTH-TEAM-A", wins=18),
            _team_map_summary("SYNTH-TEAM-B", wins=12),
            _team_map_summary("SYNTH-TEAM-C", wins=15, stage="SYNTH-STAGE-2"),
        ],
        dataset_id="SYNTHETIC-NORMALIZED-DATASET-1",
        dataset_sha256="c" * 64,
    )

    comparisons = compare_benchmarks(evidence)

    assert [(item.left.entity_id, item.right.entity_id) for item in comparisons] == [
        ("SYNTH-TEAM-A", "SYNTH-TEAM-B")
    ]
    assert (comparisons[0].left_n, comparisons[0].right_n) == (30, 30)
    assert comparisons[0].difference == Decimal("0.2")
    assert "does not establish a performance pattern" in comparisons[0].note


def test_team_map_projection_keeps_small_support_labeled_without_thresholding() -> None:
    evidence = project_team_benchmark_evidence(
        [_team_map_summary("SYNTH-TEAM-A", wins=1, maps=2)],
        dataset_id="SYNTHETIC-NORMALIZED-DATASET-1",
        dataset_sha256="c" * 64,
    )

    assert len(evidence) == 1
    assert evidence[0].n == 2
    assert evidence[0].value == Decimal("0.5")


@pytest.mark.parametrize(
    ("summary", "message"),
    [
        (_team_map_summary("SYNTH-TEAM-A", wins=0, maps=0), "INSUFFICIENT DATA"),
        (_team_map_summary("SYNTH-TEAM-A", wins=31, maps=30), "numerator"),
        (_team_round_summary("SYNTH-TEAM-A", "unknown"), "side"),
        (replace(_team_round_summary("SYNTH-TEAM-A"), map_name=None), "map_name"),
        (object(), "TeamMapSummary or TeamRoundSummary"),
    ],
)
def test_team_projection_rejects_unusable_or_unsupported_summaries(
    summary: object, message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        project_team_benchmark_evidence(
            [summary],  # type: ignore[list-item]
            dataset_id="SYNTHETIC-NORMALIZED-DATASET-1",
            dataset_sha256="c" * 64,
        )
