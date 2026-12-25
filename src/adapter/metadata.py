"""Validated readers for the GRID starter repository's metadata tables (FR-29)."""

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Mapping

from src.core.errors import ConfigError, DataIntegrityError, NotFoundError

MetadataRecord = Mapping[str, str | None]
MetadataKey = tuple[str, ...]


@dataclass(frozen=True)
class _TableSpec:
    filename: str
    key_fields: tuple[str, ...]
    required_fields: tuple[str, ...]


_TABLE_SPECS: Final = (
    _TableSpec(
        "tournaments.csv",
        ("title", "tournament_id"),
        (
            "title",
            "tournament_id",
            "tournament_name",
            "event",
            "event_tournament_id",
            "stage",
            "series_count",
            "first_scheduled",
            "last_scheduled",
        ),
    ),
    _TableSpec(
        "teams.csv",
        ("title", "team_id"),
        (
            "title",
            "team_id",
            "name",
            "other_names",
            "series_count",
            "events",
            "first_seen",
            "last_seen",
        ),
    ),
    _TableSpec(
        "players.csv",
        ("title", "player_id"),
        (
            "title",
            "player_id",
            "name",
            "other_names",
            "latest_team_id",
            "latest_team_name",
            "team_ids",
            "series_count",
            "first_seen",
            "last_seen",
        ),
    ),
    _TableSpec(
        "characters.csv",
        ("title", "character_id"),
        ("title", "character_id", "name", "games_played"),
    ),
    _TableSpec(
        "games.csv",
        ("title", "series_id", "game_id", "session"),
        (
            "title",
            "series_id",
            "game_id",
            "game_number",
            "map",
            "patch",
            "started_at",
            "finished",
            "winner_team_id",
            "team1_id",
            "team1_name",
            "team1_side",
            "team1_score",
            "team2_id",
            "team2_name",
            "team2_side",
            "team2_score",
            "session",
            "session_valid",
        ),
    ),
    _TableSpec(
        "rosters.csv",
        ("title", "series_id", "game_id", "session", "player_id"),
        (
            "title",
            "series_id",
            "game_id",
            "game_number",
            "team_id",
            "team_name",
            "side",
            "player_id",
            "player_name",
            "character_id",
            "character_name",
            "participation_status",
            "session",
        ),
    ),
)


@dataclass(frozen=True)
class MetadataCatalog:
    tournaments: Mapping[MetadataKey, MetadataRecord]
    teams: Mapping[MetadataKey, MetadataRecord]
    players: Mapping[MetadataKey, MetadataRecord]
    characters: Mapping[MetadataKey, MetadataRecord]
    games: Mapping[MetadataKey, MetadataRecord]
    rosters: Mapping[MetadataKey, MetadataRecord]
    row_counts: Mapping[str, int]

    def resolve_team(self, title: str, team_id: str) -> MetadataRecord | None:
        return self.teams.get((title, team_id))

    def resolve_player(self, title: str, player_id: str) -> MetadataRecord | None:
        return self.players.get((title, player_id))

    def resolve_character(self, title: str, character_id: str) -> MetadataRecord | None:
        return self.characters.get((title, character_id))

    def resolve_tournament_candidates(
        self, title: str, event: str, stage: str
    ) -> tuple[MetadataRecord, ...]:
        return tuple(
            record
            for key, record in self.tournaments.items()
            if key[0] == title and record.get("event") == event and record.get("stage") == stage
        )

    def resolve_game(
        self, title: str, series_id: str, game_id: str, session: str
    ) -> MetadataRecord | None:
        return self.games.get((title, series_id, game_id, session))


def _read_table(path: Path, spec: _TableSpec) -> tuple[dict[MetadataKey, MetadataRecord], int]:
    indexed: dict[MetadataKey, MetadataRecord] = {}
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream, strict=True)
            headers = next(reader, None)
            if not headers:
                raise DataIntegrityError(
                    f"{spec.filename} is empty or has no header", field="header"
                )
            if len(headers) != len(set(headers)):
                raise DataIntegrityError(
                    f"{spec.filename} contains duplicate column names", field="header"
                )
            missing = set(spec.required_fields) - set(headers)
            if missing:
                raise DataIntegrityError(
                    f"{spec.filename} is missing required columns: {', '.join(sorted(missing))}",
                    field="header",
                )

            row_count = 0
            for row_index, values in enumerate(reader):
                if len(values) != len(headers):
                    raise DataIntegrityError(
                        f"{spec.filename} row {row_index}: column count does not match the header",
                        row_index=row_index,
                        field="row",
                    )
                raw = dict(zip(headers, values, strict=True))
                title = raw["title"]
                if title not in {"val", "lol"}:
                    raise DataIntegrityError(
                        f"{spec.filename} row {row_index}: title must be 'val' or 'lol'",
                        row_index=row_index,
                        field="title",
                    )

                key_values = tuple(raw[field] for field in spec.key_fields)
                for field, value in zip(spec.key_fields, key_values, strict=True):
                    if not value or value.strip() != value:
                        raise DataIntegrityError(
                            f"{spec.filename} row {row_index}: "
                            f"{field} must be non-empty without padding",
                            row_index=row_index,
                            field=field,
                        )
                if key_values in indexed:
                    raise DataIntegrityError(
                        f"{spec.filename} row {row_index}: duplicate key {key_values!r}",
                        row_index=row_index,
                        field=spec.key_fields[-1],
                    )

                indexed[key_values] = {
                    field: value if value != "" else None for field, value in raw.items()
                }
                row_count += 1
    except FileNotFoundError as exc:
        raise NotFoundError(
            f"GRID metadata table {path.name} does not exist",
            remediation="Check that STL_DATA_DIR points to the complete starter repository.",
        ) from exc
    except UnicodeDecodeError as exc:
        raise DataIntegrityError(f"{spec.filename} is not valid UTF-8", field="document") from exc
    except csv.Error as exc:
        raise DataIntegrityError(f"{spec.filename} is malformed: {exc}", field="document") from exc
    except OSError as exc:
        raise ConfigError(f"{spec.filename}: cannot read {path}") from exc

    return indexed, row_count


def load_metadata(data_dir: Path) -> MetadataCatalog:
    """Load and validate all six documented metadata tables without persisting them."""
    try:
        root = data_dir.resolve(strict=True)
    except FileNotFoundError as exc:
        raise NotFoundError(
            f"STL_DATA_DIR {data_dir} does not exist",
            remediation="Set STL_DATA_DIR to the external GRID starter repository root.",
        ) from exc
    except OSError as exc:
        raise ConfigError(f"STL_DATA_DIR: cannot access {data_dir}") from exc

    if not root.is_dir():
        raise ConfigError(f"STL_DATA_DIR: {data_dir} must be a directory")

    try:
        metadata_dir = (root / "meta").resolve(strict=True)
    except FileNotFoundError as exc:
        raise NotFoundError(
            f"GRID metadata directory under {data_dir} does not exist",
            remediation="Check that STL_DATA_DIR points to the complete starter repository.",
        ) from exc
    except OSError as exc:
        raise ConfigError(
            f"STL_DATA_DIR: cannot access the metadata directory under {data_dir}"
        ) from exc

    if not metadata_dir.is_dir() or not metadata_dir.is_relative_to(root):
        raise DataIntegrityError("meta/ must be a directory within STL_DATA_DIR", field="meta")

    tables: dict[str, dict[MetadataKey, MetadataRecord]] = {}
    row_counts: dict[str, int] = {}
    for spec in _TABLE_SPECS:
        table_path = (metadata_dir / spec.filename).resolve(strict=False)
        if not table_path.is_relative_to(metadata_dir):
            raise DataIntegrityError(
                f"meta/{spec.filename} resolves outside the metadata directory",
                field=spec.filename,
            )
        table, row_count = _read_table(table_path, spec)
        tables[spec.filename] = table
        row_counts[spec.filename] = row_count

    return MetadataCatalog(
        tournaments=tables["tournaments.csv"],
        teams=tables["teams.csv"],
        players=tables["players.csv"],
        characters=tables["characters.csv"],
        games=tables["games.csv"],
        rosters=tables["rosters.csv"],
        row_counts=row_counts,
    )
