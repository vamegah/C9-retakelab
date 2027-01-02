"""Eligibility-aware map and round result summaries (FR-35)."""

from dataclasses import dataclass, field
from typing import TypeAlias

from src.core.errors import ValidationError
from src.core.metric_provenance import MetricProvenance, sort_provenance

Context: TypeAlias = tuple[str | None, str | None, str | None]


def _context_sort_key(context: Context) -> tuple[str, str, str]:
    return (
        context[0] if context[0] is not None else "",
        context[1] if context[1] is not None else "",
        context[2] if context[2] is not None else "",
    )


def _require_text(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value or value.strip() != value:
        raise ValidationError(f"{field_name}: must be non-empty text")


@dataclass
class _MetricCounts:
    wins: int = 0
    support: int = 0
    missing: int = 0
    provenance: set[MetricProvenance] = field(default_factory=set)


@dataclass(frozen=True)
class TeamMapSample:
    team_id: str
    map_name: str
    competition: str | None
    stage: str | None
    patch: str | None
    game_id: str
    won: bool | None
    eligible: bool
    provenance: MetricProvenance


@dataclass(frozen=True)
class TeamMapSummary:
    team_id: str
    map_name: str
    competition: str | None
    stage: str | None
    patch: str | None
    wins: int
    maps: int
    n: int
    missing_result_n: int
    provenance: tuple[MetricProvenance, ...]

    @property
    def win_rate(self) -> float | None:
        return self.wins / self.maps if self.maps else None


@dataclass(frozen=True)
class TeamRoundSample:
    team_id: str
    side: str | None
    map_name: str | None
    competition: str | None
    stage: str | None
    patch: str | None
    game_id: str
    round_id: str
    won: bool | None
    completed: bool
    eligible: bool
    provenance: MetricProvenance


@dataclass(frozen=True)
class TeamRoundSummary:
    team_id: str
    side: str
    map_name: str | None
    competition: str | None
    stage: str | None
    patch: str | None
    rounds_won: int
    rounds: int
    n: int
    missing_result_n: int
    provenance: tuple[MetricProvenance, ...]

    @property
    def win_rate(self) -> float | None:
        return self.rounds_won / self.rounds if self.rounds else None


@dataclass(frozen=True)
class TeamMetricAvailability:
    metric_id: str
    available: bool
    reason: str | None


@dataclass(frozen=True)
class TeamRoundConversionSummary:
    team_id: str
    game_id: str
    map_name: str | None
    competition: str | None
    stage: str | None
    patch: str | None
    rounds_won: int
    rounds: int
    n: int
    missing_result_n: int
    provenance: tuple[MetricProvenance, ...]

    @property
    def conversion_rate(self) -> float | None:
        return self.rounds_won / self.rounds if self.rounds else None


def _validate_sample(sample: TeamMapSample | TeamRoundSample) -> None:
    for field_name in ("team_id", "game_id"):
        _require_text(getattr(sample, field_name), field_name)
    if type(sample.eligible) is not bool:
        raise ValidationError("eligible: must be a boolean")
    if sample.won is not None and type(sample.won) is not bool:
        raise ValidationError("won: must be a boolean or missing")
    if not isinstance(sample.provenance, MetricProvenance):
        raise ValidationError("provenance: must be a valid MetricProvenance")
    if sample.provenance.game_id != sample.game_id:
        raise ValidationError("provenance game_id does not match the sample")
    for field_name in ("competition", "stage", "patch"):
        value = getattr(sample, field_name)
        if value is not None:
            _require_text(value, field_name)
    if isinstance(sample, TeamRoundSample):
        if sample.side is not None:
            _require_text(sample.side, "side")
            if sample.side not in {"attacker", "defender"}:
                raise ValidationError("side: must be 'attacker' or 'defender'")
        if sample.map_name is not None:
            _require_text(sample.map_name, "map_name")


def summarize_team_map_results(
    samples: list[TeamMapSample] | tuple[TeamMapSample, ...],
) -> tuple[TeamMapSummary, ...]:
    grouped: dict[tuple[str, str, Context], _MetricCounts] = {}
    seen: set[tuple[str, str, str, Context]] = set()
    for sample in samples:
        _validate_sample(sample)
        _require_text(sample.map_name, "map_name")
        key = (
            sample.team_id,
            sample.map_name,
            (sample.competition, sample.stage, sample.patch),
        )
        support_key = (*key[:2], sample.game_id, key[2])
        if support_key in seen:
            raise ValidationError("duplicate team/game map-result support")
        seen.add(support_key)
        if not sample.eligible:
            continue
        state = grouped.setdefault(key, _MetricCounts())
        state.provenance.add(sample.provenance)
        if sample.won is None:
            state.missing += 1
            continue
        state.support += 1
        state.wins += int(sample.won)

    results: list[TeamMapSummary] = []
    for (team_id, map_name, context), state in sorted(
        grouped.items(), key=lambda item: (item[0][0], item[0][1], *_context_sort_key(item[0][2]))
    ):
        maps = state.support
        results.append(
            TeamMapSummary(
                team_id=team_id,
                map_name=map_name,
                competition=context[0],
                stage=context[1],
                patch=context[2],
                wins=state.wins,
                maps=maps,
                n=maps,
                missing_result_n=state.missing,
                provenance=sort_provenance(state.provenance),
            )
        )
    return tuple(results)


def summarize_team_round_results(
    samples: list[TeamRoundSample] | tuple[TeamRoundSample, ...],
) -> tuple[TeamRoundSummary, ...]:
    grouped: dict[tuple[str, str, str | None, Context], _MetricCounts] = {}
    seen: set[tuple[str, str, str, Context]] = set()
    for sample in samples:
        _validate_sample(sample)
        _require_text(sample.round_id, "round_id")
        if type(sample.completed) is not bool:
            raise ValidationError("completed: must be a boolean")
        context = (sample.competition, sample.stage, sample.patch)
        support_key = (sample.team_id, sample.game_id, sample.round_id, context)
        if support_key in seen:
            raise ValidationError("duplicate team/game/round support")
        seen.add(support_key)
        if not sample.eligible or not sample.completed or sample.side is None:
            continue
        if sample.side not in {"attacker", "defender"}:
            raise ValidationError("side: must be 'attacker' or 'defender'")
        key = (sample.team_id, sample.side, sample.map_name, context)
        state = grouped.setdefault(key, _MetricCounts())
        state.provenance.add(sample.provenance)
        if sample.won is None:
            state.missing += 1
            continue
        state.support += 1
        state.wins += int(sample.won)

    results: list[TeamRoundSummary] = []
    for (team_id, side, map_name, context), state in sorted(
        grouped.items(),
        key=lambda item: (
            item[0][0],
            item[0][1],
            item[0][2] if item[0][2] is not None else "",
            *_context_sort_key(item[0][3]),
        ),
    ):
        rounds = state.support
        results.append(
            TeamRoundSummary(
                team_id=team_id,
                side=side,
                map_name=map_name,
                competition=context[0],
                stage=context[1],
                patch=context[2],
                rounds_won=state.wins,
                rounds=rounds,
                n=rounds,
                missing_result_n=state.missing,
                provenance=sort_provenance(state.provenance),
            )
        )
    return tuple(results)


def summarize_team_round_conversion(
    samples: list[TeamRoundSample] | tuple[TeamRoundSample, ...],
) -> tuple[TeamRoundConversionSummary, ...]:
    grouped: dict[tuple[str, str, str | None, Context], _MetricCounts] = {}
    seen: set[tuple[str, str, str, Context]] = set()
    for sample in samples:
        _validate_sample(sample)
        _require_text(sample.round_id, "round_id")
        if type(sample.completed) is not bool:
            raise ValidationError("completed: must be a boolean")
        context = (sample.competition, sample.stage, sample.patch)
        support_key = (sample.team_id, sample.game_id, sample.round_id, context)
        if support_key in seen:
            raise ValidationError("duplicate team/game/round support")
        seen.add(support_key)
        if not sample.eligible or not sample.completed:
            continue
        key = (sample.team_id, sample.game_id, sample.map_name, context)
        state = grouped.setdefault(key, _MetricCounts())
        state.provenance.add(sample.provenance)
        if sample.won is None:
            state.missing += 1
            continue
        state.support += 1
        state.wins += int(sample.won)

    results: list[TeamRoundConversionSummary] = []
    for (team_id, game_id, map_name, context), state in sorted(
        grouped.items(),
        key=lambda item: (
            item[0][0],
            item[0][1],
            item[0][2] if item[0][2] is not None else "",
            *_context_sort_key(item[0][3]),
        ),
    ):
        rounds = state.support
        results.append(
            TeamRoundConversionSummary(
                team_id=team_id,
                game_id=game_id,
                map_name=map_name,
                competition=context[0],
                stage=context[1],
                patch=context[2],
                rounds_won=state.wins,
                rounds=rounds,
                n=rounds,
                missing_result_n=state.missing,
                provenance=sort_provenance(state.provenance),
            )
        )
    return tuple(results)


def team_metric_availability() -> tuple[TeamMetricAvailability, ...]:
    """Expose unsupported FR-35 definitions instead of synthesizing a value."""
    return (
        TeamMetricAvailability("map_win_rate", True, None),
        TeamMetricAvailability("attack_defense_round_win_rate", True, None),
        TeamMetricAvailability(
            "round_conversion",
            True,
            None,
        ),
        TeamMetricAvailability(
            "pistol_round_performance",
            False,
            "No pistol-round flag or round-ordinal rule is verified in the "
            "project source contract.",
        ),
        TeamMetricAvailability(
            "economy_eco_performance",
            False,
            "Source money/loadout fields have no approved eco classification or "
            "performance formula.",
        ),
    )
