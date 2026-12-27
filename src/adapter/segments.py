"""Source-backed competition segment projection (FR-34)."""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import TypedDict

from src.adapter.metadata import MetadataCatalog, MetadataKey, MetadataRecord, load_metadata
from src.adapter.series_index import SeriesIndexEntry, read_series_index
from src.core.eligibility import GameEligibility, assess_game
from src.core.errors import DataIntegrityError
from src.core.filters import CompetitionSegment

GameKey = tuple[str, str, str, str]
RosterKey = tuple[str, str, str, str, str]


class _SeriesContext(TypedDict):
    competition_id: str | None
    competition_name: str | None
    tournament_id: str | None
    tournament_name: str | None
    stage: str | None


def _optional_source_text(value: str | None) -> str | None:
    return value if value is not None and value.strip() else None


def _series_context(entry: SeriesIndexEntry, catalog: MetadataCatalog) -> _SeriesContext:
    event = _optional_source_text(entry.event)
    stage = _optional_source_text(entry.stage)
    candidates = (
        catalog.resolve_tournament_candidates("val", event, stage)
        if event is not None and stage is not None
        else ()
    )
    event_ids = {
        event_id
        for candidate in candidates
        if (event_id := _optional_source_text(candidate.get("event_tournament_id"))) is not None
    }
    unique_tournament = candidates[0] if len(candidates) == 1 else None
    return {
        "competition_id": next(iter(event_ids)) if len(event_ids) == 1 else None,
        "competition_name": event,
        "tournament_id": (
            _optional_source_text(unique_tournament.get("tournament_id"))
            if unique_tournament is not None
            else None
        ),
        "tournament_name": (
            _optional_source_text(unique_tournament.get("tournament_name"))
            if unique_tournament is not None
            else None
        ),
        "stage": stage,
    }


def _resolved_name(
    records: Mapping[MetadataKey, MetadataRecord],
    identifier: str | None,
    fallback: str | None,
) -> str | None:
    if identifier is not None:
        record = records.get(("val", identifier))
        if record is not None:
            name = _optional_source_text(record.get("name"))
            if name is not None:
                return name
    return _optional_source_text(fallback)


def _make_segment(
    entry: SeriesIndexEntry,
    catalog: MetadataCatalog,
    game: MetadataRecord | None,
    eligibility: GameEligibility | None,
    *,
    team_id: str | None = None,
    team_name: str | None = None,
    player_id: str | None = None,
    player_name: str | None = None,
    agent_id: str | None = None,
    agent_name: str | None = None,
    side: str | None = None,
) -> CompetitionSegment:
    context = _series_context(entry, catalog)
    return CompetitionSegment(
        series_id=entry.series_id,
        competition_id=context["competition_id"],
        competition_name=context["competition_name"],
        tournament_id=context["tournament_id"],
        tournament_name=context["tournament_name"],
        stage=context["stage"],
        game_id=eligibility.game_id if eligibility is not None else None,
        session=eligibility.session if eligibility is not None else None,
        session_valid=eligibility.session_valid if eligibility is not None else None,
        finished=eligibility.finished if eligibility is not None else None,
        team_id=team_id,
        team_name=team_name,
        player_id=player_id,
        player_name=player_name,
        map_name=_optional_source_text(game.get("map")) if game is not None else None,
        agent_id=agent_id,
        agent_name=agent_name,
        patch=_optional_source_text(game.get("patch")) if game is not None else None,
        side=_optional_source_text(side),
    )


def _team_segments(
    entry: SeriesIndexEntry,
    game: MetadataRecord,
    eligibility: GameEligibility,
    catalog: MetadataCatalog,
    *,
    excluded_team_ids: set[str],
) -> list[CompetitionSegment]:
    segments: list[CompetitionSegment] = []
    for team_number in (1, 2):
        team_id = game.get(f"team{team_number}_id")
        team_name = game.get(f"team{team_number}_name")
        if team_id is None and team_name is None:
            continue
        if team_id is not None and team_id in excluded_team_ids:
            continue
        segments.append(
            _make_segment(
                entry,
                catalog,
                game,
                eligibility,
                team_id=team_id,
                team_name=_resolved_name(catalog.teams, team_id, team_name),
                side=_optional_source_text(game.get(f"team{team_number}_side")),
            )
        )
    if not segments and not excluded_team_ids:
        segments.append(_make_segment(entry, catalog, game, eligibility))
    return segments


def _roster_segment(
    entry: SeriesIndexEntry,
    game: MetadataRecord,
    eligibility: GameEligibility,
    roster: MetadataRecord,
    catalog: MetadataCatalog,
) -> CompetitionSegment:
    team_id = roster.get("team_id")
    player_id = roster.get("player_id")
    agent_id = roster.get("character_id")
    return _make_segment(
        entry,
        catalog,
        game,
        eligibility,
        team_id=team_id,
        team_name=_resolved_name(catalog.teams, team_id, roster.get("team_name")),
        player_id=player_id,
        player_name=_resolved_name(catalog.players, player_id, roster.get("player_name")),
        agent_id=agent_id,
        agent_name=_resolved_name(catalog.characters, agent_id, roster.get("character_name")),
        side=_optional_source_text(roster.get("side")),
    )


def build_competition_segments(
    entries: Iterable[SeriesIndexEntry], catalog: MetadataCatalog
) -> tuple[CompetitionSegment, ...]:
    """Project validated index and metadata rows without inferring ambiguous identities."""
    entries_by_series: dict[str, SeriesIndexEntry] = {}
    for entry in entries:
        if entry.series_id in entries_by_series:
            raise DataIntegrityError(
                f"series.csv contains duplicate series_id {entry.series_id!r}",
                field="series_id",
            )
        entries_by_series[entry.series_id] = entry

    games_by_series: dict[str, list[tuple[GameKey, MetadataRecord]]] = defaultdict(list)
    games_by_key: dict[GameKey, MetadataRecord] = {}
    for metadata_key, row in sorted(catalog.games.items()):
        if len(metadata_key) != 4:
            raise DataIntegrityError("games.csv metadata key has an invalid shape", field="session")
        game_key: GameKey = (
            metadata_key[0],
            metadata_key[1],
            metadata_key[2],
            metadata_key[3],
        )
        if game_key[0] != "val":
            continue
        if game_key[1] not in entries_by_series:
            raise DataIntegrityError(
                f"games.csv series_id {game_key[1]!r} is not present in val/series.csv",
                field="series_id",
            )
        eligibility = assess_game(row)
        if (
            eligibility.title,
            eligibility.series_id,
            eligibility.game_id,
            eligibility.session,
        ) != game_key:
            raise DataIntegrityError(
                "games.csv key does not match the row's title, series_id, game_id, and session",
                field="session",
            )
        games_by_series[game_key[1]].append((game_key, row))
        games_by_key[game_key] = row

    rosters_by_game: dict[GameKey, list[tuple[RosterKey, MetadataRecord]]] = defaultdict(list)
    for metadata_key, row in sorted(catalog.rosters.items()):
        if len(metadata_key) != 5:
            raise DataIntegrityError(
                "rosters.csv metadata key has an invalid shape", field="session"
            )
        roster_key: RosterKey = (
            metadata_key[0],
            metadata_key[1],
            metadata_key[2],
            metadata_key[3],
            metadata_key[4],
        )
        if roster_key[0] != "val":
            continue
        roster_game_key: GameKey = (
            roster_key[0],
            roster_key[1],
            roster_key[2],
            roster_key[3],
        )
        if (
            row.get("title") != roster_key[0]
            or row.get("series_id") != roster_key[1]
            or row.get("game_id") != roster_key[2]
            or row.get("session") != roster_key[3]
            or row.get("player_id") != roster_key[4]
        ):
            raise DataIntegrityError(
                "rosters.csv key does not match its row identity fields",
                field="session",
            )
        if roster_game_key not in games_by_key:
            raise DataIntegrityError(
                "rosters.csv row exists without matching games.csv session",
                field="session",
            )
        rosters_by_game[roster_game_key].append((roster_key, row))

    segments: list[CompetitionSegment] = []
    for series_id, entry in sorted(entries_by_series.items()):
        game_rows = games_by_series.get(series_id, [])
        if not game_rows:
            segments.append(_make_segment(entry, catalog, None, None))
            continue

        for game_key, game in game_rows:
            eligibility = assess_game(game)
            roster_rows = rosters_by_game.get(game_key, [])
            if not roster_rows:
                segments.extend(
                    _team_segments(entry, game, eligibility, catalog, excluded_team_ids=set())
                )
                continue

            segments.extend(
                _roster_segment(entry, game, eligibility, roster, catalog)
                for _, roster in roster_rows
            )
            roster_team_ids = {
                team_id
                for _, roster in roster_rows
                if (team_id := roster.get("team_id")) is not None
            }
            segments.extend(
                _team_segments(
                    entry,
                    game,
                    eligibility,
                    catalog,
                    excluded_team_ids=roster_team_ids,
                )
            )

    return tuple(segments)


def load_competition_segments(data_dir: Path) -> tuple[CompetitionSegment, ...]:
    """Load the external source index and metadata, then build local filter segments."""
    entries = read_series_index(data_dir)
    catalog = load_metadata(data_dir)
    return build_competition_segments(entries, catalog)
