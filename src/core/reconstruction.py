"""Pure, session-scoped reconstruction of GRID event-feed state (FR-32)."""

from collections.abc import Iterable, Iterator, Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from enum import StrEnum

from src.core.errors import DataIntegrityError


class ReconstructionIssueReason(StrEnum):
    MISSING_FEED_START = "MISSING_FEED_START"
    MISSING_FEED_END = "MISSING_FEED_END"
    INVALID_SEQUENCE = "INVALID_SEQUENCE"
    UNRESOLVED_REVERSAL = "UNRESOLVED_REVERSAL"
    DUPLICATE_REVERSAL = "DUPLICATE_REVERSAL"
    STATE_REPLAY_REQUIRED = "STATE_REPLAY_REQUIRED"
    UNMERGEABLE_PARTIAL_STATE = "UNMERGEABLE_PARTIAL_STATE"
    MISSING_FULL_STATE = "MISSING_FULL_STATE"
    NO_FULL_STATE = "NO_FULL_STATE"


@dataclass(frozen=True)
class ReconstructionIssue:
    reason: ReconstructionIssueReason
    sequence_number: int | None
    event_id: str | None


@dataclass(frozen=True)
class ReconstructedSession:
    series_id: str
    session_number: int
    first_sequence_number: int | None
    last_sequence_number: int | None
    envelope_count: int
    event_count: int
    feed_ended: bool
    state_complete: bool
    series_state: Mapping[str, object] | None
    event_ids: tuple[str, ...]
    state_event_ids: tuple[str, ...]
    reversed_event_ids: tuple[str, ...]
    rolled_back_game_ids: tuple[str, ...]
    issues: tuple[ReconstructionIssue, ...]


@dataclass(frozen=True)
class _ValidatedEvent:
    event_id: str
    event_type: str
    action: str
    actor: Mapping[str, object]
    actor_type: str
    target: Mapping[str, object]
    target_type: str
    target_id: str
    includes_full_state: bool
    series_state: Mapping[str, object] | None
    series_state_delta: Mapping[str, object] | None
    reverted_event_id: str | None


def _required_text(value: object, *, field_name: str, sequence: int) -> str:
    if not isinstance(value, str) or not value or value.strip() != value:
        raise DataIntegrityError(
            f"GRID event sequence {sequence}: {field_name} must be non-empty text",
            row_index=sequence,
            field=field_name,
        )
    return value


def _mapping(value: object, *, field_name: str, sequence: int) -> Mapping[str, object]:
    if not isinstance(value, Mapping) or not all(isinstance(key, str) for key in value):
        raise DataIntegrityError(
            f"GRID event sequence {sequence}: {field_name} must be an object",
            row_index=sequence,
            field=field_name,
        )
    return value


def _optional_mapping(
    value: object, *, field_name: str, sequence: int
) -> Mapping[str, object] | None:
    if value is None:
        return None
    return _mapping(value, field_name=field_name, sequence=sequence)


def _validate_event(value: object, *, sequence: int) -> _ValidatedEvent:
    event = _mapping(value, field_name="events", sequence=sequence)
    event_id = _required_text(event.get("id"), field_name="event.id", sequence=sequence)
    event_type = _required_text(event.get("type"), field_name="event.type", sequence=sequence)
    action = _required_text(event.get("action"), field_name="event.action", sequence=sequence)
    actor = _mapping(event.get("actor"), field_name="event.actor", sequence=sequence)
    target = _mapping(event.get("target"), field_name="event.target", sequence=sequence)
    actor_type = _required_text(actor.get("type"), field_name="actor.type", sequence=sequence)
    target_type = _required_text(target.get("type"), field_name="target.type", sequence=sequence)
    _required_text(actor.get("id"), field_name="actor.id", sequence=sequence)
    target_id = _required_text(target.get("id"), field_name="target.id", sequence=sequence)
    if event_type != f"{actor_type}-{action}-{target_type}":
        raise DataIntegrityError(
            f"GRID event sequence {sequence}: type does not match actor/action/target",
            row_index=sequence,
            field="type",
        )

    full_state = event.get("includesFullState")
    if type(full_state) is not bool:
        raise DataIntegrityError(
            f"GRID event sequence {sequence}: includesFullState must be boolean",
            row_index=sequence,
            field="includesFullState",
        )
    series_state = _optional_mapping(
        event.get("seriesState"), field_name="seriesState", sequence=sequence
    )
    series_state_delta = _optional_mapping(
        event.get("seriesStateDelta"), field_name="seriesStateDelta", sequence=sequence
    )
    reverted_event_id = event.get("revertedEventId")
    if reverted_event_id is not None:
        reverted_event_id = _required_text(
            reverted_event_id, field_name="revertedEventId", sequence=sequence
        )

    return _ValidatedEvent(
        event_id=event_id,
        event_type=event_type,
        action=action,
        actor=actor,
        actor_type=actor_type,
        target=target,
        target_type=target_type,
        target_id=target_id,
        includes_full_state=full_state,
        series_state=series_state,
        series_state_delta=series_state_delta,
        reverted_event_id=reverted_event_id,
    )


def _validate_envelope(
    value: object, *, series_id: str, envelope_index: int
) -> tuple[int, tuple[_ValidatedEvent, ...]]:
    envelope = _mapping(value, field_name="envelope", sequence=envelope_index)
    actual_series_id = _required_text(
        envelope.get("seriesId"), field_name="seriesId", sequence=envelope_index
    )
    _required_text(envelope.get("id"), field_name="id", sequence=envelope_index)
    _required_text(
        envelope.get("correlationId"), field_name="correlationId", sequence=envelope_index
    )
    _required_text(envelope.get("occurredAt"), field_name="occurredAt", sequence=envelope_index)
    if actual_series_id != series_id:
        raise DataIntegrityError(
            f"GRID envelope {envelope_index}: seriesId does not match the requested series",
            row_index=envelope_index,
            field="seriesId",
        )
    sequence = envelope.get("sequenceNumber")
    if type(sequence) is not int or sequence < 1:
        raise DataIntegrityError(
            f"GRID envelope {envelope_index}: sequenceNumber must be a positive integer",
            row_index=envelope_index,
            field="sequenceNumber",
        )
    events = envelope.get("events")
    if not isinstance(events, list) or not events:
        raise DataIntegrityError(
            f"GRID envelope {sequence}: events must be a non-empty array",
            row_index=sequence,
            field="events",
        )
    return sequence, tuple(_validate_event(event, sequence=sequence) for event in events)


class _StateMergeError(Exception):
    pass


def _copy_mapping(value: Mapping[str, object]) -> dict[str, object]:
    return deepcopy(dict(value))


def _merge_mapping(current: Mapping[str, object], patch: Mapping[str, object]) -> dict[str, object]:
    merged = current if isinstance(current, dict) else dict(current)
    for key, patch_value in patch.items():
        if key in merged:
            merged[key] = _merge_value(merged[key], patch_value)
        else:
            merged[key] = deepcopy(patch_value)
    return merged


def _merge_list(current: list[object], patch: list[object]) -> list[object]:
    if not patch:
        return current
    patch_has_objects = any(isinstance(item, Mapping) for item in patch)
    if patch_has_objects:
        if not all(isinstance(item, Mapping) and isinstance(item.get("id"), str) for item in patch):
            raise _StateMergeError("partial object arrays require stable id fields")
        if not all(
            isinstance(item, Mapping) and isinstance(item.get("id"), str) for item in current
        ):
            if current:
                raise _StateMergeError("existing object arrays lack stable id fields")

        merged = current
        positions = {
            item["id"]: index
            for index, item in enumerate(merged)
            if isinstance(item, Mapping) and isinstance(item.get("id"), str)
        }
        if len(positions) != len(merged):
            raise _StateMergeError("existing object array contains duplicate ids")
        patch_ids = [item["id"] for item in patch if isinstance(item, Mapping)]
        if len(set(patch_ids)) != len(patch_ids):
            raise _StateMergeError("partial object array contains duplicate ids")
        for item in patch:
            if not isinstance(item, Mapping):
                raise _StateMergeError("partial object arrays cannot mix values and objects")
            identifier = item["id"]
            if identifier in positions:
                position = positions[identifier]
                prior = merged[position]
                if not isinstance(prior, Mapping):
                    raise _StateMergeError("object array entry is not an object")
                merged[position] = _merge_mapping(prior, item)
            else:
                positions[identifier] = len(merged)
                merged.append(deepcopy(dict(item)))
        return merged

    if any(isinstance(item, Mapping) for item in current):
        raise _StateMergeError("partial arrays cannot replace keyed objects")
    return deepcopy(patch)


def _merge_value(current: object, patch: object) -> object:
    if isinstance(current, Mapping) and isinstance(patch, Mapping):
        return _merge_mapping(current, patch)
    if isinstance(current, list) and isinstance(patch, list):
        return _merge_list(current, patch)
    return deepcopy(patch)


def _find_entities(value: object, identifier: str, found: list[Mapping[str, object]]) -> None:
    if isinstance(value, Mapping):
        if value.get("id") == identifier:
            found.append(value)
        for child in value.values():
            _find_entities(child, identifier, found)
    elif isinstance(value, list):
        for child in value:
            _find_entities(child, identifier, found)


def _apply_entity_delta(
    state: Mapping[str, object], participant: Mapping[str, object]
) -> dict[str, object]:
    delta = participant.get("stateDelta")
    if not isinstance(delta, Mapping) or not delta:
        return _copy_mapping(state)
    identifier = participant.get("id")
    if not isinstance(identifier, str):
        raise _StateMergeError("participant stateDelta has no stable id")
    matches: list[Mapping[str, object]] = []
    _find_entities(state, identifier, matches)
    if len(matches) != 1:
        raise _StateMergeError("participant stateDelta cannot be resolved uniquely by id")
    patch = {key: value for key, value in delta.items() if key != "statePath"}

    def merge_match(value: object) -> object:
        if isinstance(value, Mapping):
            if value.get("id") == identifier:
                return _merge_mapping(value, patch)
            return {key: merge_match(child) for key, child in value.items()}
        if isinstance(value, list):
            return [merge_match(child) for child in value]
        return value

    merged = merge_match(state)
    if not isinstance(merged, dict):
        raise _StateMergeError("participant stateDelta changed the root state type")
    return merged


def _without_rolled_back_games(
    state: Mapping[str, object], rolled_back_game_ids: set[str], *, copy_state: bool = False
) -> dict[str, object]:
    copied = (
        deepcopy(dict(state)) if copy_state else (state if isinstance(state, dict) else dict(state))
    )
    games = copied.get("games")
    if isinstance(games, list) and rolled_back_game_ids:
        copied["games"] = [
            game
            for game in games
            if not isinstance(game, Mapping) or game.get("id") not in rolled_back_game_ids
        ]
    return copied


@dataclass
class _SessionBuilder:
    series_id: str
    session_number: int
    first_sequence_number: int | None = None
    last_sequence_number: int | None = None
    envelope_count: int = 0
    event_count: int = 0
    feed_ended: bool = False
    series_state: dict[str, object] | None = None
    event_ids: list[str] = field(default_factory=list)
    state_event_ids: list[str] = field(default_factory=list)
    seen_event_ids: set[str] = field(default_factory=set)
    event_identity_by_id: dict[str, tuple[str, str, str, str]] = field(default_factory=dict)
    started_game_by_event_id: dict[str, str] = field(default_factory=dict)
    reversed_event_ids: set[str] = field(default_factory=set)
    rolled_back_game_ids: set[str] = field(default_factory=set)
    issues: list[ReconstructionIssue] = field(default_factory=list)

    def add_issue(
        self,
        reason: ReconstructionIssueReason,
        sequence_number: int | None,
        event_id: str | None,
    ) -> None:
        issue = ReconstructionIssue(reason, sequence_number, event_id)
        if issue not in self.issues:
            self.issues.append(issue)

    def invalidate_state(
        self,
        reason: ReconstructionIssueReason,
        sequence_number: int,
        event_id: str | None,
    ) -> None:
        self.series_state = None
        self.state_event_ids.clear()
        self.add_issue(reason, sequence_number, event_id)

    def process_event(self, event: _ValidatedEvent, sequence_number: int) -> None:
        if event.event_id in self.seen_event_ids:
            raise DataIntegrityError(
                f"GRID event sequence {sequence_number}: duplicate event id",
                row_index=sequence_number,
                field="id",
            )

        is_reversal = event.action.startswith("!")
        if is_reversal:
            reverted_id = event.reverted_event_id
            if reverted_id is None:
                self.invalidate_state(
                    ReconstructionIssueReason.UNRESOLVED_REVERSAL,
                    sequence_number,
                    event.event_id,
                )
            else:
                prior_identity = self.event_identity_by_id.get(reverted_id)
                if prior_identity is None or prior_identity != (
                    event.actor_type,
                    event.action[1:],
                    event.target_type,
                    event.target_id,
                ):
                    self.invalidate_state(
                        ReconstructionIssueReason.UNRESOLVED_REVERSAL,
                        sequence_number,
                        event.event_id,
                    )
                elif reverted_id in self.reversed_event_ids:
                    self.invalidate_state(
                        ReconstructionIssueReason.DUPLICATE_REVERSAL,
                        sequence_number,
                        event.event_id,
                    )
                else:
                    self.reversed_event_ids.add(reverted_id)
                    rolled_back_game = self.started_game_by_event_id.get(reverted_id)
                    if rolled_back_game is not None:
                        self.rolled_back_game_ids.add(rolled_back_game)
                    self.invalidate_state(
                        ReconstructionIssueReason.STATE_REPLAY_REQUIRED,
                        sequence_number,
                        event.event_id,
                    )
        elif event.reverted_event_id is not None:
            raise DataIntegrityError(
                f"GRID event sequence {sequence_number}: "
                "revertedEventId requires a reversal action",
                row_index=sequence_number,
                field="revertedEventId",
            )

        self.seen_event_ids.add(event.event_id)
        self.event_ids.append(event.event_id)
        self.event_identity_by_id[event.event_id] = (
            event.actor_type,
            event.action,
            event.target_type,
            event.target_id,
        )
        if event.event_type == "series-started-game":
            self.started_game_by_event_id[event.event_id] = event.target_id

        if event.includes_full_state:
            if event.series_state is not None:
                self.series_state = _without_rolled_back_games(
                    event.series_state, self.rolled_back_game_ids, copy_state=True
                )
                self.state_event_ids = [event.event_id]
            elif event.event_type not in {"grid-started-feed", "grid-ended-feed"}:
                self.invalidate_state(
                    ReconstructionIssueReason.MISSING_FULL_STATE,
                    sequence_number,
                    event.event_id,
                )
            return

        if self.series_state is None:
            return

        patch = event.series_state if event.series_state is not None else event.series_state_delta
        try:
            if patch is not None:
                merged = _merge_mapping(self.series_state, patch)
                self.series_state = _without_rolled_back_games(merged, self.rolled_back_game_ids)
                self.state_event_ids.append(event.event_id)
            if event.series_state is None:
                applied_participant_delta = False
                for participant in (event.actor, event.target):
                    delta = participant.get("stateDelta")
                    if isinstance(delta, Mapping) and delta:
                        self.series_state = _apply_entity_delta(self.series_state, participant)
                        applied_participant_delta = True
                if patch is None and applied_participant_delta:
                    self.state_event_ids.append(event.event_id)
        except _StateMergeError:
            self.invalidate_state(
                ReconstructionIssueReason.UNMERGEABLE_PARTIAL_STATE,
                sequence_number,
                event.event_id,
            )

    def finish(self, *, feed_ended: bool) -> ReconstructedSession:
        self.feed_ended = feed_ended
        if not feed_ended:
            self.add_issue(
                ReconstructionIssueReason.MISSING_FEED_END,
                self.last_sequence_number,
                None,
            )
        if self.series_state is None:
            self.add_issue(
                ReconstructionIssueReason.NO_FULL_STATE,
                self.last_sequence_number,
                None,
            )
        return ReconstructedSession(
            series_id=self.series_id,
            session_number=self.session_number,
            first_sequence_number=self.first_sequence_number,
            last_sequence_number=self.last_sequence_number,
            envelope_count=self.envelope_count,
            event_count=self.event_count,
            feed_ended=self.feed_ended,
            state_complete=self.series_state is not None,
            series_state=deepcopy(self.series_state),
            event_ids=tuple(self.event_ids),
            state_event_ids=tuple(self.state_event_ids),
            reversed_event_ids=tuple(sorted(self.reversed_event_ids)),
            rolled_back_game_ids=tuple(sorted(self.rolled_back_game_ids)),
            issues=tuple(self.issues),
        )


def reconstruct_feed_sessions(
    envelopes: Iterable[Mapping[str, object]], *, series_id: str
) -> Iterator[ReconstructedSession]:
    """Stream one series feed and yield each independently reconstructed session."""
    if not isinstance(series_id, str) or not series_id or series_id.strip() != series_id:
        raise DataIntegrityError("series_id must be non-empty text", field="series_id")

    builder: _SessionBuilder | None = None
    session_number = 0
    for envelope_index, envelope in enumerate(envelopes):
        sequence_number, events = _validate_envelope(
            envelope, series_id=series_id, envelope_index=envelope_index
        )
        start_positions = [
            index for index, event in enumerate(events) if event.event_type == "grid-started-feed"
        ]
        end_positions = [
            index for index, event in enumerate(events) if event.event_type == "grid-ended-feed"
        ]
        if len(start_positions) > 1 or len(end_positions) > 1:
            raise DataIntegrityError(
                f"GRID envelope {sequence_number}: duplicate feed boundary event",
                row_index=sequence_number,
                field="events",
            )
        if start_positions:
            if start_positions[0] != 0:
                raise DataIntegrityError(
                    f"GRID envelope {sequence_number}: grid-started-feed must be first",
                    row_index=sequence_number,
                    field="events",
                )
            if builder is not None:
                yield builder.finish(feed_ended=False)
            session_number += 1
            builder = _SessionBuilder(series_id=series_id, session_number=session_number)
            if sequence_number != 1:
                builder.add_issue(
                    ReconstructionIssueReason.INVALID_SEQUENCE,
                    sequence_number,
                    events[0].event_id,
                )
        elif builder is None:
            session_number += 1
            builder = _SessionBuilder(series_id=series_id, session_number=session_number)
            builder.add_issue(
                ReconstructionIssueReason.MISSING_FEED_START,
                sequence_number,
                events[0].event_id,
            )

        if builder is None:
            raise RuntimeError("feed session builder was not initialized")
        if (
            builder.last_sequence_number is not None
            and sequence_number <= builder.last_sequence_number
        ):
            builder.invalidate_state(
                ReconstructionIssueReason.INVALID_SEQUENCE,
                sequence_number,
                events[0].event_id,
            )
        if builder.first_sequence_number is None:
            builder.first_sequence_number = sequence_number
        builder.last_sequence_number = sequence_number
        builder.envelope_count += 1
        builder.event_count += len(events)
        for event in events:
            builder.process_event(event, sequence_number)

        if end_positions:
            if end_positions[0] != len(events) - 1:
                raise DataIntegrityError(
                    f"GRID envelope {sequence_number}: grid-ended-feed must be last",
                    row_index=sequence_number,
                    field="events",
                )
            yield builder.finish(feed_ended=True)
            builder = None

    if builder is not None:
        yield builder.finish(feed_ended=False)
