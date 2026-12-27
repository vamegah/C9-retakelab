"""Pure ability evidence joins and descriptive usage summaries (FR-37)."""

from collections import Counter
from dataclasses import dataclass

from src.core.errors import DataIntegrityError, ValidationError
from src.core.metric_provenance import MetricProvenance, SourceDigest, sort_provenance
from src.core.metric_vectors import Vector3
from src.core.team_metrics import TeamRoundSample

_QUALITY_VALUES = frozenset(
    {"ok", "gap_exceeded", "missing_after", "missing_before", "missing_both"}
)


def _require_text(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value or value.strip() != value:
        raise ValidationError(f"{field_name}: must be non-empty text")


@dataclass(frozen=True)
class AbilityEventRef:
    event_id: str
    series_id: str
    game_id: str
    participant_id: str
    agent_id: str | None
    occurred_at: str
    session: str
    eligible: bool
    reversed: bool
    rolled_back: bool
    provenance: MetricProvenance
    competition: str | None = None
    stage: str | None = None
    map_name: str | None = None
    patch: str | None = None
    team_id: str | None = None
    round_id: str | None = None

    def __post_init__(self) -> None:
        for field_name in (
            "event_id",
            "series_id",
            "game_id",
            "participant_id",
            "occurred_at",
            "session",
        ):
            _require_text(getattr(self, field_name), field_name)
        if self.agent_id is not None:
            _require_text(self.agent_id, "agent_id")
        for field_name in (
            "competition",
            "stage",
            "map_name",
            "patch",
            "team_id",
            "round_id",
        ):
            value = getattr(self, field_name)
            if value is not None:
                _require_text(value, field_name)
        if any(
            type(value) is not bool for value in (self.eligible, self.reversed, self.rolled_back)
        ):
            raise ValidationError("event eligibility and state flags must be booleans")
        if (
            self.provenance.series_id != self.series_id
            or self.provenance.game_id != self.game_id
            or self.provenance.session != self.session
            or self.event_id not in self.provenance.event_ids
        ):
            raise ValidationError("event provenance does not match the event reference")


@dataclass(frozen=True)
class AbilitySupplementEvidence:
    event_id: str | None
    series_id: str
    game_id: str
    participant_id: str
    in_grid: bool
    occurred_at: str
    ability_id: str | None
    slot: str
    charges_consumed: int
    quality: str
    position: Vector3 | None
    aim: Vector3 | None
    velocity: Vector3 | None
    source_sha256: str

    def __post_init__(self) -> None:
        if self.event_id is not None:
            _require_text(self.event_id, "event_id")
        for field_name in ("series_id", "game_id", "participant_id", "occurred_at", "slot"):
            _require_text(getattr(self, field_name), field_name)
        if self.ability_id is not None:
            _require_text(self.ability_id, "ability_id")
        if type(self.in_grid) is not bool:
            raise ValidationError("in_grid: must be a boolean")
        if type(self.charges_consumed) is not int or self.charges_consumed < 0:
            raise ValidationError("charges_consumed: must be a non-negative integer")
        if not isinstance(self.quality, str) or self.quality not in _QUALITY_VALUES:
            raise ValidationError("quality: unsupported source value")
        SourceDigest("ability_supplement", self.source_sha256)
        for field_name in ("position", "aim", "velocity"):
            value = getattr(self, field_name)
            if value is not None and not isinstance(value, Vector3):
                raise ValidationError(f"{field_name}: must be a validated three-dimensional vector")


@dataclass(frozen=True)
class AbilityObservation:
    event_id: str
    series_id: str
    game_id: str
    participant_id: str
    agent_id: str | None
    ability_id: str | None
    slot: str
    occurred_at: str
    charges_consumed: int
    quality: str
    position: Vector3 | None
    aim: Vector3 | None
    velocity: Vector3 | None
    provenance: MetricProvenance
    competition: str | None
    stage: str | None
    map_name: str | None
    patch: str | None
    team_id: str | None
    round_id: str | None


@dataclass(frozen=True)
class AbilityJoinResult:
    observations: tuple[AbilityObservation, ...]
    off_grid_n: int
    missing_event_id_n: int
    unmatched_n: int
    missing_supplement_n: int
    reversed_n: int
    rolled_back_n: int
    ineligible_n: int

    @property
    def matched_n(self) -> int:
        return len(self.observations)


@dataclass(frozen=True)
class AbilityUsageSummary:
    series_id: str
    game_id: str
    participant_id: str
    agent_id: str | None
    ability_id: str | None
    slot: str
    competition: str | None
    stage: str | None
    map_name: str | None
    patch: str | None
    team_id: str | None
    casts: int
    charges_consumed: int
    n: int
    location_n: int
    quality_counts: tuple[tuple[str, int], ...]
    provenance: tuple[MetricProvenance, ...]


@dataclass(frozen=True)
class AbilityRoundOutcomeSummary:
    series_id: str
    game_id: str
    team_id: str
    participant_id: str
    agent_id: str | None
    ability_id: str | None
    slot: str
    competition: str | None
    stage: str | None
    map_name: str | None
    patch: str | None
    rounds_with_cast_n: int
    rounds_won: int
    n: int
    missing_result_n: int
    provenance: tuple[MetricProvenance, ...]

    @property
    def observed_round_win_rate(self) -> float | None:
        return self.rounds_won / self.n if self.n else None


@dataclass(frozen=True)
class AbilityRoundOutcomeReport:
    summaries: tuple[AbilityRoundOutcomeSummary, ...]
    round_id_unavailable_n: int
    team_id_unavailable_n: int
    unmatched_round_n: int
    missing_result_n: int


@dataclass
class _AbilityRoundCounts:
    observed_rounds: set[str]
    won_rounds: set[str]
    missing_result_rounds: set[str]
    provenance: set[MetricProvenance]


def _join_provenance(
    event: AbilityEventRef, supplement: AbilitySupplementEvidence
) -> MetricProvenance:
    supplement_digest = SourceDigest("ability_supplement", supplement.source_sha256)
    digests = (*event.provenance.source_digests, supplement_digest)
    if len({digest.source for digest in digests}) != len(digests):
        raise ValidationError("joined provenance contains duplicate source roles")
    event_ids = tuple(sorted(set(event.provenance.event_ids) | {event.event_id}))
    return MetricProvenance(
        series_id=event.series_id,
        game_id=event.game_id,
        session=event.session,
        event_ids=event_ids,
        source_digests=tuple(sorted(digests)),
    )


def join_ability_supplements(
    supplements: list[AbilitySupplementEvidence] | tuple[AbilitySupplementEvidence, ...],
    events: list[AbilityEventRef] | tuple[AbilityEventRef, ...],
) -> AbilityJoinResult:
    """Join only on the source event ID and account for every non-join outcome."""
    event_by_id: dict[str, AbilityEventRef] = {}
    for event in events:
        if not isinstance(event, AbilityEventRef):
            raise ValidationError("events: all entries must be ability event references")
        if event.event_id in event_by_id:
            raise ValidationError("events: duplicate event id")
        event_by_id[event.event_id] = event

    seen_supplement_ids: set[str] = set()
    observations: list[AbilityObservation] = []
    off_grid_n = 0
    missing_event_id_n = 0
    unmatched_n = 0
    missing_supplement_n = 0
    reversed_n = 0
    rolled_back_n = 0
    ineligible_n = 0
    for supplement in supplements:
        if not isinstance(supplement, AbilitySupplementEvidence):
            raise ValidationError("supplements: all entries must be validated ability evidence")
        if not supplement.in_grid:
            off_grid_n += 1
            continue
        if supplement.event_id is None:
            missing_event_id_n += 1
            continue
        if supplement.event_id in seen_supplement_ids:
            raise ValidationError("supplements: duplicate event id")
        seen_supplement_ids.add(supplement.event_id)
        matched_event = event_by_id.get(supplement.event_id)
        if matched_event is None:
            unmatched_n += 1
            continue
        mismatched_fields = tuple(
            field_name
            for field_name, supplement_value, event_value in (
                ("series_id", supplement.series_id, matched_event.series_id),
                ("game_id", supplement.game_id, matched_event.game_id),
                ("participant_id", supplement.participant_id, matched_event.participant_id),
                ("occurred_at", supplement.occurred_at, matched_event.occurred_at),
            )
            if supplement_value != event_value
        )
        if mismatched_fields:
            raise DataIntegrityError(
                f"supplement {', '.join(mismatched_fields)} does not match the joined GRID event",
                field=mismatched_fields[0],
            )
        if matched_event.reversed:
            reversed_n += 1
            continue
        if matched_event.rolled_back:
            rolled_back_n += 1
            continue
        if not matched_event.eligible:
            ineligible_n += 1
            continue
        vectors_available = supplement.quality in {
            "ok",
            "missing_after",
            "missing_before",
        }
        observations.append(
            AbilityObservation(
                event_id=matched_event.event_id,
                series_id=matched_event.series_id,
                game_id=matched_event.game_id,
                participant_id=matched_event.participant_id,
                agent_id=matched_event.agent_id,
                ability_id=supplement.ability_id,
                slot=supplement.slot,
                occurred_at=supplement.occurred_at,
                charges_consumed=supplement.charges_consumed,
                quality=supplement.quality,
                position=supplement.position if vectors_available else None,
                aim=supplement.aim if vectors_available else None,
                velocity=supplement.velocity if vectors_available else None,
                provenance=_join_provenance(matched_event, supplement),
                competition=matched_event.competition,
                stage=matched_event.stage,
                map_name=matched_event.map_name,
                patch=matched_event.patch,
                team_id=matched_event.team_id,
                round_id=matched_event.round_id,
            )
        )

    supplement_event_ids = seen_supplement_ids
    missing_supplement_n = sum(
        1
        for event_id, event in event_by_id.items()
        if event.eligible
        and not event.reversed
        and not event.rolled_back
        and event_id not in supplement_event_ids
    )

    return AbilityJoinResult(
        observations=tuple(sorted(observations, key=lambda item: item.event_id)),
        off_grid_n=off_grid_n,
        missing_event_id_n=missing_event_id_n,
        unmatched_n=unmatched_n,
        missing_supplement_n=missing_supplement_n,
        reversed_n=reversed_n,
        rolled_back_n=rolled_back_n,
        ineligible_n=ineligible_n,
    )


def summarize_ability_usage(
    observations: list[AbilityObservation] | tuple[AbilityObservation, ...],
) -> tuple[AbilityUsageSummary, ...]:
    grouped: dict[tuple[object, ...], list[AbilityObservation]] = {}
    seen: set[str] = set()
    for observation in observations:
        if observation.event_id in seen:
            raise ValidationError("observations: duplicate event id")
        seen.add(observation.event_id)
        key = (
            observation.series_id,
            observation.game_id,
            observation.participant_id,
            observation.agent_id,
            observation.ability_id,
            observation.slot,
            observation.competition,
            observation.stage,
            observation.map_name,
            observation.patch,
            observation.team_id,
        )
        grouped.setdefault(key, []).append(observation)

    results: list[AbilityUsageSummary] = []
    for group_key, group in sorted(
        grouped.items(),
        key=lambda item: tuple("" if value is None else str(value) for value in item[0]),
    ):
        results.append(
            AbilityUsageSummary(
                series_id=str(group_key[0]),
                game_id=str(group_key[1]),
                participant_id=str(group_key[2]),
                agent_id=group_key[3] if isinstance(group_key[3], str) else None,
                ability_id=group_key[4] if isinstance(group_key[4], str) else None,
                slot=str(group_key[5]),
                competition=group_key[6] if isinstance(group_key[6], str) else None,
                stage=group_key[7] if isinstance(group_key[7], str) else None,
                map_name=group_key[8] if isinstance(group_key[8], str) else None,
                patch=group_key[9] if isinstance(group_key[9], str) else None,
                team_id=group_key[10] if isinstance(group_key[10], str) else None,
                casts=len(group),
                charges_consumed=sum(item.charges_consumed for item in group),
                n=len(group),
                location_n=sum(
                    item.position is not None and item.aim is not None and item.velocity is not None
                    for item in group
                ),
                quality_counts=tuple(sorted(Counter(item.quality for item in group).items())),
                provenance=sort_provenance({item.provenance for item in group}),
            )
        )
    return tuple(results)


def _combined_round_provenance(
    observation: AbilityObservation, round_sample: TeamRoundSample
) -> MetricProvenance:
    if (
        observation.series_id != round_sample.provenance.series_id
        or observation.game_id != round_sample.game_id
        or observation.provenance.session != round_sample.provenance.session
    ):
        raise DataIntegrityError("ability cast and round provenance do not share context")
    digest_by_role: dict[str, SourceDigest] = {}
    for digest in (*observation.provenance.source_digests, *round_sample.provenance.source_digests):
        existing = digest_by_role.get(digest.source)
        if existing is not None and existing.sha256 != digest.sha256:
            raise DataIntegrityError("ability cast and round source digests disagree")
        digest_by_role[digest.source] = digest
    event_ids = tuple(
        sorted(set(observation.provenance.event_ids) | set(round_sample.provenance.event_ids))
    )
    return MetricProvenance(
        series_id=observation.series_id,
        game_id=observation.game_id,
        session=observation.provenance.session,
        event_ids=event_ids,
        source_digests=tuple(sorted(digest_by_role.values())),
    )


def summarize_ability_round_outcomes(
    observations: list[AbilityObservation] | tuple[AbilityObservation, ...],
    rounds: list[TeamRoundSample] | tuple[TeamRoundSample, ...],
) -> AbilityRoundOutcomeReport:
    """Describe observed round outcomes for rounds with a matching ability cast."""
    rounds_by_key: dict[tuple[str, str, str, str], TeamRoundSample] = {}
    for candidate_round in rounds:
        if not isinstance(candidate_round, TeamRoundSample):
            raise ValidationError("rounds: all entries must be team round samples")
        if not candidate_round.eligible or not candidate_round.completed:
            continue
        if candidate_round.provenance.game_id != candidate_round.game_id:
            raise ValidationError("round provenance game_id does not match the sample")
        key = (
            candidate_round.provenance.series_id,
            candidate_round.game_id,
            candidate_round.round_id,
            candidate_round.team_id,
        )
        if key in rounds_by_key:
            raise ValidationError("rounds: duplicate completed team-round outcome")
        rounds_by_key[key] = candidate_round

    grouped: dict[tuple[object, ...], _AbilityRoundCounts] = {}
    seen_event_ids: set[str] = set()
    round_id_unavailable_n = 0
    team_id_unavailable_n = 0
    unmatched_round_n = 0
    for observation in observations:
        if observation.event_id in seen_event_ids:
            raise ValidationError("observations: duplicate event id")
        seen_event_ids.add(observation.event_id)
        if observation.round_id is None:
            round_id_unavailable_n += 1
            continue
        if observation.team_id is None:
            team_id_unavailable_n += 1
            continue
        key = (
            observation.series_id,
            observation.game_id,
            observation.round_id,
            observation.team_id,
        )
        round_sample = rounds_by_key.get(key)
        if round_sample is None:
            unmatched_round_n += 1
            continue
        if round_sample.won is not None and type(round_sample.won) is not bool:
            raise ValidationError("round won: must be a boolean or missing")
        if (
            observation.competition != round_sample.competition
            or observation.stage != round_sample.stage
            or observation.map_name != round_sample.map_name
            or observation.patch != round_sample.patch
        ):
            raise DataIntegrityError("ability cast and round competition context disagree")
        aggregation_key = (
            observation.series_id,
            observation.game_id,
            observation.team_id,
            observation.participant_id,
            observation.agent_id,
            observation.ability_id,
            observation.slot,
            observation.competition,
            observation.stage,
            observation.map_name,
            observation.patch,
        )
        state = grouped.setdefault(
            aggregation_key,
            _AbilityRoundCounts(set(), set(), set(), set()),
        )
        state.provenance.add(_combined_round_provenance(observation, round_sample))
        if round_sample.won is None:
            state.missing_result_rounds.add(observation.round_id)
        else:
            state.observed_rounds.add(observation.round_id)
            if round_sample.won:
                state.won_rounds.add(observation.round_id)

    summaries: list[AbilityRoundOutcomeSummary] = []
    for summary_key, state in sorted(
        grouped.items(),
        key=lambda item: tuple("" if value is None else str(value) for value in item[0]),
    ):
        summaries.append(
            AbilityRoundOutcomeSummary(
                series_id=str(summary_key[0]),
                game_id=str(summary_key[1]),
                team_id=str(summary_key[2]),
                participant_id=str(summary_key[3]),
                agent_id=summary_key[4] if isinstance(summary_key[4], str) else None,
                ability_id=summary_key[5] if isinstance(summary_key[5], str) else None,
                slot=str(summary_key[6]),
                competition=summary_key[7] if isinstance(summary_key[7], str) else None,
                stage=summary_key[8] if isinstance(summary_key[8], str) else None,
                map_name=summary_key[9] if isinstance(summary_key[9], str) else None,
                patch=summary_key[10] if isinstance(summary_key[10], str) else None,
                rounds_with_cast_n=(len(state.observed_rounds | state.missing_result_rounds)),
                rounds_won=len(state.won_rounds),
                n=len(state.observed_rounds),
                missing_result_n=len(state.missing_result_rounds),
                provenance=sort_provenance(state.provenance),
            )
        )
    return AbilityRoundOutcomeReport(
        summaries=tuple(summaries),
        round_id_unavailable_n=round_id_unavailable_n,
        team_id_unavailable_n=team_id_unavailable_n,
        unmatched_round_n=unmatched_round_n,
        missing_result_n=sum(item.missing_result_n for item in summaries),
    )
