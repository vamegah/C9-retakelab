"""Project verified GRID metadata and reconstructed feeds into metric evidence (FR-35–37)."""

import hashlib
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from src.adapter.grid import GridSourceReader
from src.adapter.metadata import MetadataCatalog, MetadataRecord
from src.adapter.series_index import SeriesIndexEntry
from src.core.ability_metrics import AbilityEventRef
from src.core.eligibility import GameEligibility, assess_game
from src.core.errors import ConfigError, DataIntegrityError, NotFoundError
from src.core.metric_provenance import MetricProvenance, SourceDigest
from src.core.player_metrics import PlayerGameSample
from src.core.reconstruction import (
    ReconstructedSession,
    ReconstructionIssueReason,
    reconstruct_feed_sessions,
)
from src.core.team_metrics import TeamMapSample, TeamRoundSample

_ABILITY_EVENT = "player-used-ability"
_PLANT_EVENT = "player-completed-plantBomb"
_DEFUSE_EVENT = "player-completed-defuseBomb"
_ROUND_STARTED_EVENT = "game-started-round"
_ROUND_ENDED_EVENT = "game-ended-round"
_CAPTURED_EVENT_TYPES = frozenset(
    {
        _ABILITY_EVENT,
        _PLANT_EVENT,
        _DEFUSE_EVENT,
        _ROUND_STARTED_EVENT,
        _ROUND_ENDED_EVENT,
    }
)


@dataclass(frozen=True)
class _CapturedEvent:
    event_id: str
    event_type: str
    participant_id: str | None
    game_id: str | None
    round_id: str | None
    occurred_at: str | None


@dataclass(frozen=True)
class _GameContext:
    row: MetadataRecord
    eligibility: GameEligibility
    complete: bool


@dataclass(frozen=True)
class CompetitiveEvidence:
    series_id: str
    team_maps: tuple[TeamMapSample, ...]
    team_rounds: tuple[TeamRoundSample, ...]
    player_games: tuple[PlayerGameSample, ...]
    ability_events: tuple[AbilityEventRef, ...]
    excluded_counts: tuple[tuple[str, int], ...]


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value and value.strip() == value else None


def _mapping(value: object) -> Mapping[str, object] | None:
    if isinstance(value, Mapping) and all(isinstance(key, str) for key in value):
        return value
    return None


def _list_of_mappings(value: object, *, field_name: str) -> tuple[Mapping[str, object], ...]:
    if value is None:
        return ()
    if not isinstance(value, list):
        raise DataIntegrityError(f"GRID source field {field_name} must be a list", field=field_name)
    mappings: list[Mapping[str, object]] = []
    for row_index, item in enumerate(value):
        mapping = _mapping(item)
        if mapping is None:
            raise DataIntegrityError(
                f"GRID source field {field_name}[{row_index}] must be an object",
                row_index=row_index,
                field=field_name,
            )
        mappings.append(mapping)
    return tuple(mappings)


def _game_id_from_event(event: Mapping[str, object]) -> str | None:
    state = _mapping(event.get("seriesState"))
    delta = _mapping(event.get("seriesStateDelta"))
    state_ids = tuple(
        game_id
        for game in _list_of_mappings(
            state.get("games") if state is not None else None,
            field_name="seriesState.games",
        )
        if (game_id := _text(game.get("id"))) is not None
    )
    delta_ids = tuple(
        game_id
        for game in _list_of_mappings(
            delta.get("games") if delta is not None else None,
            field_name="seriesStateDelta.games",
        )
        if (game_id := _text(game.get("id"))) is not None
    )
    state_unique = set(state_ids)
    delta_unique = set(delta_ids)
    if state_unique and delta_unique:
        shared_ids = state_unique & delta_unique
        return next(iter(shared_ids)) if len(shared_ids) == 1 else None
    candidates = state_unique or delta_unique
    return next(iter(candidates)) if len(candidates) == 1 else None


def _active_round_id_from_event(event: Mapping[str, object], game_id: str | None) -> str | None:
    if game_id is None:
        return None
    active_rounds: list[set[str]] = []
    for state_name in ("seriesState", "seriesStateDelta"):
        state = _mapping(event.get(state_name))
        games = _list_of_mappings(
            state.get("games") if state is not None else None,
            field_name=f"{state_name}.games",
        )
        matching_games = [game for game in games if game.get("id") == game_id]
        if not matching_games:
            continue
        round_ids = {
            round_id
            for game in matching_games
            for round_state in _round_segments(game)
            if round_state.get("finished") is False
            and (round_id := _text(round_state.get("id"))) is not None
        }
        active_rounds.append(round_ids)
    nonempty = [round_ids for round_ids in active_rounds if round_ids]
    if not nonempty:
        return None
    candidates = set.intersection(*nonempty)
    return next(iter(candidates)) if len(candidates) == 1 else None


def _source_file_digest(data_dir: Path, relative_path: Path, source_name: str) -> str:
    try:
        root = data_dir.resolve(strict=True)
        path = (root / relative_path).resolve(strict=True)
    except FileNotFoundError as exc:
        raise NotFoundError(f"GRID source file {relative_path} does not exist") from exc
    except OSError as exc:
        raise ConfigError(f"GRID source file {relative_path} cannot be accessed") from exc
    if not root.is_dir() or not path.is_relative_to(root):
        raise DataIntegrityError(
            f"GRID source file {relative_path} escapes STL_DATA_DIR", field=source_name
        )
    try:
        with path.open("rb") as source:
            return hashlib.file_digest(source, "sha256").hexdigest()
    except OSError as exc:
        raise ConfigError(f"GRID source file {relative_path} cannot be read") from exc


def _provenance(
    series_id: str,
    game_id: str,
    session_number: int,
    event_ids: tuple[str, ...],
    source_digests: tuple[SourceDigest, ...],
) -> MetricProvenance:
    return MetricProvenance(
        series_id=series_id,
        game_id=game_id,
        session=str(session_number),
        event_ids=tuple(dict.fromkeys(event_ids)),
        source_digests=source_digests,
    )


def _optional_counter(
    value: object, *, field_name: str, game_id: str, player_id: str
) -> int | None:
    if value is None:
        return None
    if type(value) is not int or value < 0:
        raise DataIntegrityError(
            f"GRID player {player_id} in game {game_id} has invalid {field_name}",
            field=field_name,
        )
    return value


def _complete_event_log(session: ReconstructedSession) -> bool:
    if (
        not session.feed_ended
        or not session.state_complete
        or session.first_sequence_number != 1
        or session.last_sequence_number is None
        or session.last_sequence_number - session.first_sequence_number + 1
        != session.envelope_count
    ):
        return False
    incomplete_reasons = {
        ReconstructionIssueReason.MISSING_FEED_START,
        ReconstructionIssueReason.MISSING_FEED_END,
        ReconstructionIssueReason.INVALID_SEQUENCE,
        ReconstructionIssueReason.UNRESOLVED_REVERSAL,
        ReconstructionIssueReason.DUPLICATE_REVERSAL,
        ReconstructionIssueReason.UNMERGEABLE_PARTIAL_STATE,
        ReconstructionIssueReason.MISSING_FULL_STATE,
        ReconstructionIssueReason.NO_FULL_STATE,
    }
    return not any(issue.reason in incomplete_reasons for issue in session.issues)


def _round_segments(game: Mapping[str, object]) -> Iterator[Mapping[str, object]]:
    pending = list(_list_of_mappings(game.get("segments"), field_name="game.segments"))
    while pending:
        segment = pending.pop()
        if segment.get("type") == "round":
            yield segment
        pending.extend(_list_of_mappings(segment.get("segments"), field_name="segment.segments"))


def _capture_relevant_events(
    source: GridSourceReader, entry: SeriesIndexEntry
) -> tuple[tuple[ReconstructedSession, ...], dict[tuple[int, str], _CapturedEvent]]:
    captured: dict[tuple[int, str], _CapturedEvent] = {}
    session_number = 0

    def envelopes() -> Iterator[Mapping[str, object]]:
        nonlocal session_number
        for record in source.stream(entry.feed_path, series_id=entry.series_id, feed_kind="event"):
            envelope = record.payload
            events_value = envelope.get("events")
            events = events_value if isinstance(events_value, list) else []
            if any(
                isinstance(event, Mapping) and event.get("type") == "grid-started-feed"
                for event in events
            ):
                session_number += 1
            elif session_number == 0:
                session_number = 1
            occurred_at = _text(envelope.get("occurredAt"))
            for value in events:
                event = _mapping(value)
                if event is None or event.get("type") not in _CAPTURED_EVENT_TYPES:
                    continue
                event_id = _text(event.get("id"))
                if event_id is None:
                    continue
                actor = _mapping(event.get("actor"))
                target = _mapping(event.get("target"))
                game_id = _game_id_from_event(event)
                event_type = str(event["type"])
                target_round_id = (
                    _text(target.get("id"))
                    if target is not None and target.get("type") == "round"
                    else None
                )
                captured[(session_number, event_id)] = _CapturedEvent(
                    event_id=event_id,
                    event_type=event_type,
                    participant_id=_text(actor.get("id")) if actor is not None else None,
                    game_id=game_id,
                    round_id=(
                        target_round_id
                        if event_type in {_ROUND_STARTED_EVENT, _ROUND_ENDED_EVENT}
                        else _active_round_id_from_event(event, game_id)
                    ),
                    occurred_at=occurred_at,
                )
            yield envelope

    sessions = tuple(reconstruct_feed_sessions(envelopes(), series_id=entry.series_id))
    return sessions, captured


def project_series_competitive_evidence(
    data_dir: Path,
    entry: SeriesIndexEntry,
    catalog: MetadataCatalog,
) -> CompetitiveEvidence:
    """Project one external series at a time; raw feed payloads are never persisted."""
    source = GridSourceReader(data_dir)
    feed_sha256 = source.sha256(entry.feed_path, feed_kind="event")
    index_sha256 = _source_file_digest(data_dir, Path("val") / "series.csv", "series_index")
    games_sha256 = _source_file_digest(data_dir, Path("meta") / "games.csv", "games_metadata")
    rosters_sha256 = _source_file_digest(data_dir, Path("meta") / "rosters.csv", "rosters_metadata")
    event_digests = (
        SourceDigest("event_feed", feed_sha256),
        SourceDigest("series_index", index_sha256),
    )
    game_digests = (*event_digests, SourceDigest("games_metadata", games_sha256))
    roster_digests = (
        *game_digests,
        SourceDigest("rosters_metadata", rosters_sha256),
    )

    game_rows: dict[tuple[str, str], MetadataRecord] = {}
    for row in catalog.games.values():
        if row.get("title") == "val" and row.get("series_id") == entry.series_id:
            game_id = _text(row.get("game_id"))
            metadata_session = _text(row.get("session"))
            if game_id is not None and metadata_session is not None:
                game_rows[(game_id, metadata_session)] = row
    roster_rows: dict[tuple[str, str, str], MetadataRecord] = {}
    for row in catalog.rosters.values():
        if row.get("title") == "val" and row.get("series_id") == entry.series_id:
            game_id = _text(row.get("game_id"))
            metadata_session = _text(row.get("session"))
            player_id = _text(row.get("player_id"))
            if game_id is not None and metadata_session is not None and player_id is not None:
                roster_rows[(game_id, metadata_session, player_id)] = row

    sessions, captured = _capture_relevant_events(source, entry)
    team_maps: list[TeamMapSample] = []
    team_rounds: list[TeamRoundSample] = []
    player_games: list[PlayerGameSample] = []
    ability_events: list[AbilityEventRef] = []
    excluded: Counter[str] = Counter()

    for session in sessions:
        session_number = session.session_number
        session_key = str(session_number)
        session_complete = session.feed_ended and session.state_complete
        event_log_complete = _complete_event_log(session)
        state = session.series_state
        if not session_complete or state is None:
            excluded["INCOMPLETE_RECONSTRUCTED_SESSION"] += 1
        if not event_log_complete:
            excluded["INCOMPLETE_EVENT_LOG"] += 1
        state_games = (
            _list_of_mappings(state.get("games"), field_name="seriesState.games")
            if state is not None
            else ()
        )
        if not state_games:
            excluded["SERIES_STATE_GAMES_MISSING"] += 1
        games_by_id = {
            game_id: game for game in state_games if (game_id := _text(game.get("id"))) is not None
        }
        contexts: dict[str, _GameContext] = {}
        for (game_id, game_session), row in game_rows.items():
            if game_session != session_key:
                continue
            eligibility = assess_game(row)
            complete = session_complete and game_id in games_by_id
            contexts[game_id] = _GameContext(row, eligibility, complete)
            if not eligibility.eligible:
                excluded["INELIGIBLE_GAME_SESSION"] += 1
            elif not complete:
                excluded["ELIGIBLE_METADATA_WITHOUT_COMPLETE_STATE"] += 1

        session_event_ids = set(session.event_ids)
        reversed_event_ids = set(session.reversed_event_ids)
        rolled_back_game_ids = set(session.rolled_back_game_ids)
        captured_for_session = {
            event_id: event
            for (event_session, event_id), event in captured.items()
            if event_session == session_number and event_id in session_event_ids
        }
        current_round_by_game: dict[str, str] = {}
        ability_round_ids: dict[str, str] = {}
        for event_id in session.event_ids:
            event = captured_for_session.get(event_id)
            if event is None:
                continue
            if event.event_id in reversed_event_ids or event.game_id in rolled_back_game_ids:
                continue
            if event.event_type == _ROUND_STARTED_EVENT:
                if event.game_id is None or event.round_id is None:
                    excluded["ROUND_START_ID_UNAVAILABLE"] += 1
                    continue
                if event.game_id in current_round_by_game:
                    excluded["ROUND_START_WITHOUT_PRIOR_END"] += 1
                current_round_by_game[event.game_id] = event.round_id
            elif event.event_type == _ROUND_ENDED_EVENT:
                if event.game_id is None:
                    excluded["ROUND_END_GAME_ID_UNAVAILABLE"] += 1
                    continue
                active_round_id = current_round_by_game.get(event.game_id)
                if active_round_id is None:
                    excluded["ROUND_END_WITHOUT_PRIOR_START"] += 1
                elif event.round_id is not None and event.round_id != active_round_id:
                    excluded["ROUND_END_ID_MISMATCH"] += 1
                    current_round_by_game.pop(event.game_id, None)
                else:
                    current_round_by_game.pop(event.game_id, None)
            elif event.event_type == _ABILITY_EVENT:
                if event.game_id is None:
                    continue
                active_round_id = current_round_by_game.get(event.game_id)
                if (
                    event.round_id is not None
                    and active_round_id is not None
                    and event.round_id != active_round_id
                ):
                    excluded["ABILITY_EVENT_ROUND_ID_MISMATCH"] += 1
                    continue
                resolved_round_id = event.round_id or active_round_id
                if resolved_round_id is not None:
                    ability_round_ids[event.event_id] = resolved_round_id

        objective_counts: Counter[tuple[str, str, str]] = Counter()
        for event in captured_for_session.values():
            if event.event_type == _ABILITY_EVENT:
                if (
                    event.game_id is None
                    or event.participant_id is None
                    or event.occurred_at is None
                ):
                    excluded["ABILITY_EVENT_CONTEXT_MISSING"] += 1
                    continue
                context = contexts.get(event.game_id)
                roster = roster_rows.get((event.game_id, session_key, event.participant_id))
                agent_id = _text(roster.get("character_id")) if roster is not None else None
                team_id = _text(roster.get("team_id")) if roster is not None else None
                round_id = ability_round_ids.get(event.event_id)
                if round_id is None:
                    excluded["ABILITY_EVENT_ROUND_ID_UNAVAILABLE"] += 1
                event_provenance = _provenance(
                    entry.series_id,
                    event.game_id,
                    session_number,
                    (event.event_id,),
                    roster_digests,
                )
                ability_events.append(
                    AbilityEventRef(
                        event_id=event.event_id,
                        series_id=entry.series_id,
                        game_id=event.game_id,
                        participant_id=event.participant_id,
                        agent_id=agent_id,
                        occurred_at=event.occurred_at,
                        session=session_key,
                        eligible=(
                            context is not None
                            and context.eligibility.eligible
                            and context.complete
                            and event_log_complete
                        ),
                        reversed=event.event_id in reversed_event_ids,
                        rolled_back=(event.game_id in rolled_back_game_ids),
                        provenance=event_provenance,
                        competition=entry.event,
                        stage=entry.stage,
                        patch=(_text(context.row.get("patch")) if context is not None else None),
                        map_name=(_text(context.row.get("map")) if context is not None else None),
                        round_id=round_id,
                        team_id=team_id,
                    )
                )
                continue

            if event.event_id in reversed_event_ids:
                excluded["REVERSED_OBJECTIVE_EVENT"] += 1
                continue
            if event.game_id in rolled_back_game_ids:
                excluded["ROLLED_BACK_OBJECTIVE_EVENT"] += 1
                continue
            if event.game_id is None or event.participant_id is None:
                excluded["OBJECTIVE_EVENT_CONTEXT_MISSING"] += 1
                continue
            if not event_log_complete:
                excluded["OBJECTIVE_EVENT_INCOMPLETE_FEED"] += 1
                continue
            context = contexts.get(event.game_id)
            if context is None:
                excluded["OBJECTIVE_EVENT_GAME_METADATA_MISSING"] += 1
                continue
            if not context.complete:
                excluded["OBJECTIVE_EVENT_GAME_INCOMPLETE"] += 1
                continue
            if not context.eligibility.eligible:
                excluded["OBJECTIVE_EVENT_SESSION_INELIGIBLE"] += 1
                continue
            metric_name = "plants" if event.event_type == _PLANT_EVENT else "defuses"
            objective_counts[(event.game_id, event.participant_id, metric_name)] += 1

        for game_id, context in contexts.items():
            if not context.complete or not context.eligibility.eligible:
                continue
            row = context.row
            game = games_by_id[game_id]
            event_ids = tuple(session.state_event_ids)
            if not event_ids:
                excluded["COMPLETE_STATE_WITHOUT_EVENT_LINEAGE"] += 1
                continue
            map_name = _text(row.get("map"))
            first_team_id = _text(row.get("team1_id"))
            second_team_id = _text(row.get("team2_id"))
            winner_team_id = _text(row.get("winner_team_id"))
            team_ids = (first_team_id, second_team_id)
            game_team_states = _list_of_mappings(game.get("teams"), field_name="game.teams")
            if not game_team_states:
                excluded["GAME_TEAM_STATE_MISSING"] += 1
            state_team_ids = {
                team_id
                for team in game_team_states
                if (team_id := _text(team.get("id"))) is not None
            }
            metadata_team_ids = {team_id for team_id in team_ids if team_id is not None}
            if state_team_ids and metadata_team_ids and state_team_ids != metadata_team_ids:
                raise DataIntegrityError(
                    f"GRID game {game_id} team identities disagree with games.csv",
                    field="team_id",
                )
            state_winner_ids: set[str] = set()
            for team_state in game_team_states:
                state_won = team_state.get("won")
                if state_won is not None and type(state_won) is not bool:
                    raise DataIntegrityError(
                        f"GRID game {game_id} has an invalid team win flag",
                        field="won",
                    )
                state_team_id = _text(team_state.get("id"))
                if state_won is True and state_team_id is not None:
                    state_winner_ids.add(state_team_id)
            if len(state_winner_ids) > 1:
                raise DataIntegrityError(
                    f"GRID game {game_id} identifies multiple winning teams",
                    field="winner_team_id",
                )
            state_winner_id = next(iter(state_winner_ids), None)
            if (
                winner_team_id is not None
                and state_winner_id is not None
                and winner_team_id != state_winner_id
            ):
                raise DataIntegrityError(
                    f"games.csv winner for game {game_id} disagrees with feed state",
                    field="winner_team_id",
                )
            resolved_winner_id = winner_team_id or state_winner_id
            if map_name is None:
                excluded["MAP_NAME_MISSING"] += 1
            elif first_team_id is None or second_team_id is None:
                excluded["MAP_TEAM_IDENTITY_MISSING"] += 1
            else:
                if resolved_winner_id is not None and resolved_winner_id not in team_ids:
                    raise DataIntegrityError(
                        f"games.csv winner for game {game_id} is not one of its teams",
                        field="winner_team_id",
                    )
                for team_id in (first_team_id, second_team_id):
                    team_maps.append(
                        TeamMapSample(
                            team_id=team_id,
                            map_name=map_name,
                            competition=entry.event,
                            stage=entry.stage,
                            patch=_text(row.get("patch")),
                            game_id=game_id,
                            won=(resolved_winner_id == team_id)
                            if resolved_winner_id is not None
                            else None,
                            eligible=True,
                            provenance=_provenance(
                                entry.series_id,
                                game_id,
                                session_number,
                                event_ids,
                                game_digests,
                            ),
                        )
                    )

            seen_round_ids: set[str] = set()
            round_states = tuple(_round_segments(game))
            if not round_states:
                excluded["ROUND_SEGMENTS_UNAVAILABLE"] += 1
            for round_state in round_states:
                finished_value = round_state.get("finished")
                if finished_value is not True:
                    excluded[
                        "ROUND_NOT_FINISHED"
                        if finished_value is False
                        else "ROUND_COMPLETENESS_UNKNOWN"
                    ] += 1
                    continue
                round_id = _text(round_state.get("id"))
                if round_id is None:
                    excluded["COMPLETED_ROUND_ID_MISSING"] += 1
                    continue
                if round_id in seen_round_ids:
                    raise DataIntegrityError(
                        f"GRID game {game_id} contains duplicate completed round ids",
                        field="round_id",
                    )
                seen_round_ids.add(round_id)
                round_teams = _list_of_mappings(round_state.get("teams"), field_name="round.teams")
                if not round_teams:
                    excluded["ROUND_TEAM_STATE_MISSING"] += 1
                for team in round_teams:
                    team_id = _text(team.get("id"))
                    side = _text(team.get("side"))
                    if team_id is None:
                        excluded["ROUND_TEAM_ID_UNAVAILABLE"] += 1
                        continue
                    if metadata_team_ids and team_id not in metadata_team_ids:
                        raise DataIntegrityError(
                            f"GRID round {round_id} contains an unknown team identity",
                            field="team_id",
                        )
                    if side not in {"attacker", "defender"}:
                        excluded["ROUND_SIDE_UNAVAILABLE"] += 1
                        side = None
                    won_value = team.get("won")
                    if won_value is not None and type(won_value) is not bool:
                        raise DataIntegrityError(
                            f"GRID round {round_id} has an invalid team win flag",
                            field="won",
                        )
                    team_rounds.append(
                        TeamRoundSample(
                            team_id=team_id,
                            side=side,
                            map_name=map_name,
                            competition=entry.event,
                            stage=entry.stage,
                            patch=_text(row.get("patch")),
                            game_id=game_id,
                            round_id=round_id,
                            won=won_value,
                            completed=True,
                            eligible=True,
                            provenance=_provenance(
                                entry.series_id,
                                game_id,
                                session_number,
                                event_ids,
                                game_digests,
                            ),
                        )
                    )

            game_winner = resolved_winner_id
            for team in game_team_states:
                team_id = _text(team.get("id"))
                if team_id is None:
                    continue
                player_states = _list_of_mappings(team.get("players"), field_name="team.players")
                if not player_states:
                    excluded["TEAM_PLAYER_STATE_MISSING"] += 1
                for player in player_states:
                    player_id = _text(player.get("id"))
                    if player_id is None:
                        excluded["PLAYER_ID_MISSING"] += 1
                        continue
                    roster = roster_rows.get((game_id, session_key, player_id))
                    if roster is None:
                        excluded["PLAYER_ROSTER_MISSING"] += 1
                        continue
                    participation_status = _text(roster.get("participation_status"))
                    if participation_status not in {"active", "inactive"}:
                        excluded["ROSTER_PARTICIPATION_STATUS_UNAVAILABLE"] += 1
                        continue
                    roster_team_id = _text(roster.get("team_id"))
                    if roster_team_id is None or roster_team_id != team_id:
                        raise DataIntegrityError(
                            f"GRID player {player_id} roster team disagrees with feed state",
                            field="team_id",
                        )
                    player_games.append(
                        PlayerGameSample(
                            player_id=player_id,
                            team_id=team_id,
                            agent_id=_text(roster.get("character_id")),
                            map_name=map_name,
                            competition=entry.event,
                            stage=entry.stage,
                            patch=_text(row.get("patch")),
                            game_id=game_id,
                            participation_status=participation_status,
                            eligible=True,
                            kills=_optional_counter(
                                player.get("kills"),
                                field_name="kills",
                                game_id=game_id,
                                player_id=player_id,
                            ),
                            deaths=_optional_counter(
                                player.get("deaths"),
                                field_name="deaths",
                                game_id=game_id,
                                player_id=player_id,
                            ),
                            kill_assists=_optional_counter(
                                player.get("killAssistsGiven"),
                                field_name="killAssistsGiven",
                                game_id=game_id,
                                player_id=player_id,
                            ),
                            plants=(
                                objective_counts[(game_id, player_id, "plants")]
                                if event_log_complete
                                else None
                            ),
                            defuses=(
                                objective_counts[(game_id, player_id, "defuses")]
                                if event_log_complete
                                else None
                            ),
                            map_won=(game_winner == team_id) if game_winner is not None else None,
                            provenance=_provenance(
                                entry.series_id,
                                game_id,
                                session_number,
                                event_ids,
                                roster_digests,
                            ),
                        )
                    )

    return CompetitiveEvidence(
        series_id=entry.series_id,
        team_maps=tuple(team_maps),
        team_rounds=tuple(team_rounds),
        player_games=tuple(player_games),
        ability_events=tuple(ability_events),
        excluded_counts=tuple(sorted(excluded.items())),
    )
