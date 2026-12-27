"""Eligibility-aware player statistics and agent performance (FR-36)."""

from dataclasses import dataclass

from src.core.errors import ValidationError
from src.core.metric_provenance import MetricProvenance, sort_provenance


@dataclass(frozen=True)
class PlayerGameSample:
    player_id: str
    team_id: str
    agent_id: str | None
    map_name: str | None
    competition: str | None
    stage: str | None
    patch: str | None
    game_id: str
    participation_status: str
    eligible: bool
    kills: int | None
    deaths: int | None
    kill_assists: int | None
    plants: int | None
    defuses: int | None
    map_won: bool | None
    provenance: MetricProvenance


@dataclass(frozen=True)
class PlayerStatisticSummary:
    player_id: str
    team_id: str
    competition: str | None
    stage: str | None
    patch: str | None
    eligible_games: int
    kills: int | None
    kills_n: int
    deaths: int | None
    deaths_n: int
    kill_assists: int | None
    kill_assists_n: int
    plants: int | None
    plants_n: int
    defuses: int | None
    defuses_n: int
    provenance: tuple[MetricProvenance, ...]


@dataclass(frozen=True)
class AgentPerformanceSummary:
    player_id: str
    team_id: str
    agent_id: str
    competition: str | None
    stage: str | None
    patch: str | None
    selections_n: int
    map_wins: int
    maps_n: int
    provenance: tuple[MetricProvenance, ...]

    @property
    def map_win_rate(self) -> float | None:
        return self.map_wins / self.maps_n if self.maps_n else None


_COUNT_FIELDS = ("kills", "deaths", "kill_assists", "plants", "defuses")


def _require_text(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value or value.strip() != value:
        raise ValidationError(f"{field_name}: must be non-empty text")


def _validate_sample(sample: PlayerGameSample) -> None:
    for field_name in ("player_id", "team_id", "game_id", "participation_status"):
        _require_text(getattr(sample, field_name), field_name)
    if sample.agent_id is not None:
        _require_text(sample.agent_id, "agent_id")
    for field_name in ("map_name", "competition", "stage", "patch"):
        value = getattr(sample, field_name)
        if value is not None:
            _require_text(value, field_name)
    if sample.participation_status not in {"active", "inactive"}:
        raise ValidationError("participation_status: unsupported source value")
    if type(sample.eligible) is not bool:
        raise ValidationError("eligible: must be a boolean")
    if sample.map_won is not None and type(sample.map_won) is not bool:
        raise ValidationError("map_won: must be a boolean or missing")
    if sample.provenance.game_id != sample.game_id:
        raise ValidationError("provenance game_id does not match the sample")
    for field_name in _COUNT_FIELDS:
        value = getattr(sample, field_name)
        if value is not None and (type(value) is not int or value < 0):
            raise ValidationError(f"{field_name}: must be a non-negative integer or missing")


def _eligible_active(
    samples: list[PlayerGameSample] | tuple[PlayerGameSample, ...],
) -> tuple[PlayerGameSample, ...]:
    seen: set[tuple[str, str, str]] = set()
    accepted: list[PlayerGameSample] = []
    for sample in samples:
        _validate_sample(sample)
        support_key = (sample.player_id, sample.team_id, sample.game_id)
        if support_key in seen:
            raise ValidationError("duplicate player/game support")
        seen.add(support_key)
        if sample.eligible and sample.participation_status == "active":
            accepted.append(sample)
    return tuple(accepted)


def summarize_player_statistics(
    samples: list[PlayerGameSample] | tuple[PlayerGameSample, ...],
) -> tuple[PlayerStatisticSummary, ...]:
    grouped: dict[tuple[str, str, str | None, str | None, str | None], list[PlayerGameSample]] = {}
    for sample in _eligible_active(samples):
        key = (
            sample.player_id,
            sample.team_id,
            sample.competition,
            sample.stage,
            sample.patch,
        )
        grouped.setdefault(key, []).append(sample)

    results: list[PlayerStatisticSummary] = []
    for (player_id, team_id, competition, stage, patch), group in sorted(
        grouped.items(),
        key=lambda item: tuple(value if value is not None else "" for value in item[0]),
    ):
        totals: dict[str, int | None] = {}
        supports: dict[str, int] = {}
        for field_name in _COUNT_FIELDS:
            observed = [
                value for sample in group if (value := getattr(sample, field_name)) is not None
            ]
            totals[field_name] = sum(observed) if observed else None
            supports[field_name] = len(observed)
        results.append(
            PlayerStatisticSummary(
                player_id=player_id,
                team_id=team_id,
                competition=competition,
                stage=stage,
                patch=patch,
                eligible_games=len(group),
                kills=totals["kills"],
                kills_n=supports["kills"],
                deaths=totals["deaths"],
                deaths_n=supports["deaths"],
                kill_assists=totals["kill_assists"],
                kill_assists_n=supports["kill_assists"],
                plants=totals["plants"],
                plants_n=supports["plants"],
                defuses=totals["defuses"],
                defuses_n=supports["defuses"],
                provenance=sort_provenance({sample.provenance for sample in group}),
            )
        )
    return tuple(results)


def summarize_agent_performance(
    samples: list[PlayerGameSample] | tuple[PlayerGameSample, ...],
) -> tuple[AgentPerformanceSummary, ...]:
    grouped: dict[
        tuple[str, str, str, str | None, str | None, str | None], list[PlayerGameSample]
    ] = {}
    for sample in _eligible_active(samples):
        if sample.agent_id is None:
            continue
        key = (
            sample.player_id,
            sample.team_id,
            sample.agent_id,
            sample.competition,
            sample.stage,
            sample.patch,
        )
        grouped.setdefault(key, []).append(sample)

    results: list[AgentPerformanceSummary] = []
    for (player_id, team_id, agent_id, competition, stage, patch), group in sorted(
        grouped.items(),
        key=lambda item: tuple(value if value is not None else "" for value in item[0]),
    ):
        known_results = [sample.map_won for sample in group if sample.map_won is not None]
        results.append(
            AgentPerformanceSummary(
                player_id=player_id,
                team_id=team_id,
                agent_id=agent_id,
                competition=competition,
                stage=stage,
                patch=patch,
                selections_n=len(group),
                map_wins=sum(known_results),
                maps_n=len(known_results),
                provenance=sort_provenance({sample.provenance for sample in group}),
            )
        )
    return tuple(results)
