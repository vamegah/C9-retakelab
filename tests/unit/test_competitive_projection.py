"""Synthetic end-to-end GRID evidence projection (FR-35–37)."""

import json
from pathlib import Path

import zstandard

from src.adapter.ability_supplements import read_ability_supplements
from src.adapter.competitive_metrics import (
    _complete_event_log,
    project_series_competitive_evidence,
)
from src.adapter.metadata import MetadataCatalog
from src.adapter.series_index import SeriesIndexEntry
from src.core.ability_metrics import (
    join_ability_supplements,
    summarize_ability_round_outcomes,
    summarize_ability_usage,
)
from src.core.player_metrics import summarize_player_statistics
from src.core.reconstruction import (
    ReconstructedSession,
    ReconstructionIssue,
    ReconstructionIssueReason,
)
from src.core.team_metrics import summarize_team_map_results, summarize_team_round_results

_SERIES_ID = "SYNTH-SERIES-1"
_GAME_ID = "SYNTH-GAME-1"
_TEAM_ONE = "SYNTH-TEAM-1"
_TEAM_TWO = "SYNTH-TEAM-2"
_PLAYER_ONE = "SYNTH-PLAYER-1"
_PLAYER_TWO = "SYNTH-PLAYER-2"
_ABILITY_EVENT_ID = "SYNTH-ABILITY-EVENT"


def _session(
    *,
    first: int | None = 1,
    last: int | None = 4,
    count: int = 4,
    feed_ended: bool = True,
    state_complete: bool = True,
    issues: tuple[ReconstructionIssue, ...] = (),
) -> ReconstructedSession:
    return ReconstructedSession(
        series_id=_SERIES_ID,
        session_number=1,
        first_sequence_number=first,
        last_sequence_number=last,
        envelope_count=count,
        event_count=count,
        feed_ended=feed_ended,
        state_complete=state_complete,
        series_state={},
        event_ids=(),
        state_event_ids=(),
        reversed_event_ids=(),
        rolled_back_game_ids=(),
        issues=issues,
    )


def test_event_log_completeness_rejects_gaps_and_keeps_recovered_reversals() -> None:
    invalid_sequence = ReconstructionIssue(
        ReconstructionIssueReason.INVALID_SEQUENCE,
        sequence_number=3,
        event_id="SYNTH-EVENT-3",
    )
    recovered_reversal = ReconstructionIssue(
        ReconstructionIssueReason.STATE_REPLAY_REQUIRED,
        sequence_number=3,
        event_id="SYNTH-EVENT-3",
    )

    assert _complete_event_log(_session()) is True
    assert _complete_event_log(_session(last=5, count=4)) is False
    assert _complete_event_log(_session(issues=(invalid_sequence,))) is False
    assert _complete_event_log(_session(feed_ended=False)) is False
    assert _complete_event_log(_session(issues=(recovered_reversal,))) is True


def _event(
    event_id: str,
    actor_type: str,
    action: str,
    target_type: str,
    actor_id: str,
    target_id: str,
    *,
    includes_full_state: bool = False,
    series_state: dict[str, object] | None = None,
    series_state_delta: dict[str, object] | None = None,
    actor_state: dict[str, object] | None = None,
) -> dict[str, object]:
    return {
        "id": event_id,
        "type": f"{actor_type}-{action}-{target_type}",
        "action": action,
        "actor": {"type": actor_type, "id": actor_id, "state": actor_state},
        "target": {"type": target_type, "id": target_id},
        "includesFullState": includes_full_state,
        "seriesState": series_state,
        "seriesStateDelta": series_state_delta,
    }


def _envelope(sequence: int, events: list[dict[str, object]]) -> dict[str, object]:
    return {
        "id": f"SYNTH-ENVELOPE-{sequence}",
        "correlationId": "SYNTH-CORRELATION",
        "occurredAt": "2026-01-01T00:00:00.000Z",
        "seriesId": _SERIES_ID,
        "sequenceNumber": sequence,
        "events": events,
    }


def _write_zstd_jsonl(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = b"".join((json.dumps(row) + "\n").encode("utf-8") for row in rows)
    path.write_bytes(zstandard.ZstdCompressor().compress(data))


def _catalog() -> MetadataCatalog:
    game_row = {
        "title": "val",
        "series_id": _SERIES_ID,
        "game_id": _GAME_ID,
        "game_number": "1",
        "map": "SYNTH-MAP-A",
        "patch": "SYNTH-PATCH",
        "started_at": "2026-01-01T00:00:00Z",
        "finished": "true",
        "winner_team_id": _TEAM_ONE,
        "team1_id": _TEAM_ONE,
        "team1_name": "SYNTH-TEAM-ONE",
        "team1_side": "attacker",
        "team1_score": "1",
        "team2_id": _TEAM_TWO,
        "team2_name": "SYNTH-TEAM-TWO",
        "team2_side": "defender",
        "team2_score": "0",
        "session": "1",
        "session_valid": "true",
    }
    roster_rows = []
    for player_id, team_id, character_id in (
        (_PLAYER_ONE, _TEAM_ONE, "SYNTH-AGENT-1"),
        (_PLAYER_TWO, _TEAM_TWO, "SYNTH-AGENT-2"),
    ):
        roster_rows.append(
            {
                "title": "val",
                "series_id": _SERIES_ID,
                "game_id": _GAME_ID,
                "game_number": "1",
                "team_id": team_id,
                "team_name": team_id,
                "side": "attacker" if team_id == _TEAM_ONE else "defender",
                "player_id": player_id,
                "player_name": player_id,
                "character_id": character_id,
                "character_name": character_id,
                "participation_status": "active",
                "session": "1",
            }
        )
    return MetadataCatalog(
        tournaments={},
        teams={},
        players={},
        characters={},
        games={("val", _SERIES_ID, _GAME_ID, "1"): game_row},
        rosters={("val", _SERIES_ID, _GAME_ID, "1", row["player_id"]): row for row in roster_rows},
        row_counts={},
    )


def test_projector_builds_eligible_team_player_objective_and_ability_evidence(
    tmp_path: Path,
) -> None:
    game = {
        "id": _GAME_ID,
        "teams": [
            {
                "id": _TEAM_ONE,
                "won": True,
                "players": [
                    {
                        "id": _PLAYER_ONE,
                        "kills": 3,
                        "deaths": 1,
                        "killAssistsGiven": 2,
                    }
                ],
            },
            {
                "id": _TEAM_TWO,
                "won": False,
                "players": [
                    {
                        "id": _PLAYER_TWO,
                        "kills": 1,
                        "deaths": 3,
                        "killAssistsGiven": 0,
                    }
                ],
            },
        ],
        "segments": [
            {
                "id": "SYNTH-ROUND-1",
                "type": "round",
                "finished": True,
                "teams": [
                    {"id": _TEAM_ONE, "side": "attacker", "won": True},
                    {"id": _TEAM_TWO, "side": "defender", "won": False},
                ],
            }
        ],
    }
    state = {"id": _SERIES_ID, "games": [game]}
    actor_game = {"game": {"id": _GAME_ID}}
    feed_path = tmp_path / "val" / f"events_{_SERIES_ID}_grid.jsonl.zst"
    _write_zstd_jsonl(
        feed_path,
        [
            _envelope(
                1,
                [_event("SYNTH-START", "grid", "started", "feed", "GRID", "FEED")],
            ),
            _envelope(
                2,
                [
                    _event(
                        "SYNTH-STATE",
                        "series",
                        "started",
                        "game",
                        _SERIES_ID,
                        _GAME_ID,
                        includes_full_state=True,
                        series_state=state,
                    )
                ],
            ),
            _envelope(
                3,
                [
                    _event(
                        "SYNTH-ROUND-START",
                        "game",
                        "started",
                        "round",
                        _GAME_ID,
                        "SYNTH-ROUND-1",
                        series_state_delta={
                            "games": [
                                {
                                    "id": _GAME_ID,
                                    "segments": [
                                        {
                                            "id": "SYNTH-ROUND-1",
                                            "type": "round",
                                            "finished": False,
                                        }
                                    ],
                                }
                            ]
                        },
                    )
                ],
            ),
            _envelope(
                4,
                [
                    _event(
                        _ABILITY_EVENT_ID,
                        "player",
                        "used",
                        "ability",
                        _PLAYER_ONE,
                        "SYNTH-ABILITY-1",
                        series_state_delta={"games": [{"id": _GAME_ID}]},
                        actor_state=actor_game,
                    )
                ],
            ),
            _envelope(
                5,
                [
                    _event(
                        "SYNTH-PLANT-EVENT",
                        "player",
                        "completed",
                        "plantBomb",
                        _PLAYER_ONE,
                        "SYNTH-PLANT",
                        series_state_delta={"games": [{"id": _GAME_ID}]},
                        actor_state=actor_game,
                    )
                ],
            ),
            _envelope(
                6,
                [
                    _event(
                        "SYNTH-DEFUSE-EVENT",
                        "player",
                        "completed",
                        "defuseBomb",
                        _PLAYER_TWO,
                        "SYNTH-DEFUSE",
                        series_state_delta={"games": [{"id": _GAME_ID}]},
                        actor_state=actor_game,
                    )
                ],
            ),
            _envelope(
                7,
                [
                    _event(
                        "SYNTH-ROUND-END",
                        "game",
                        "ended",
                        "round",
                        _GAME_ID,
                        "SYNTH-ROUND-1",
                        includes_full_state=True,
                        series_state=state,
                    )
                ],
            ),
            _envelope(
                8,
                [_event("SYNTH-END", "grid", "ended", "feed", "GRID", "FEED")],
            ),
        ],
    )
    meta = tmp_path / "meta"
    meta.mkdir()
    index = tmp_path / "val" / "series.csv"
    index.parent.mkdir(parents=True, exist_ok=True)
    index.write_text(
        f"series_id,file\n{_SERIES_ID},val/events_{_SERIES_ID}_grid.jsonl.zst\n",
        encoding="utf-8",
    )
    (meta / "games.csv").write_text("synthetic games metadata\n", encoding="utf-8")
    (meta / "rosters.csv").write_text("synthetic roster metadata\n", encoding="utf-8")
    entry = SeriesIndexEntry(
        series_id=_SERIES_ID,
        feed_path=Path("val") / f"events_{_SERIES_ID}_grid.jsonl.zst",
        ability_supplement_path=Path("val-ability-supplements") / f"{_SERIES_ID}.jsonl.zst",
        event="SYNTH-COMPETITION",
        stage="SYNTH-STAGE",
        scheduled_start=None,
        teams=None,
    )
    supplement_path = tmp_path / entry.ability_supplement_path
    _write_zstd_jsonl(
        supplement_path,
        [
            {
                "series_id": _SERIES_ID,
                "game_id": _GAME_ID,
                "grid_event_id": _ABILITY_EVENT_ID,
                "in_grid": True,
                "occurred_at": "2026-01-01T00:00:00.000Z",
                "player_id": _PLAYER_ONE,
                "ability": "SYNTH-ABILITY-1",
                "slot": "ABILITY_1",
                "charges_consumed": 1,
                "interpolated": {
                    "position": {"x": 1, "y": 2, "z": 3},
                    "view": {"x": 0, "y": 1, "z": 0},
                    "velocity": {"x": 4, "y": 5, "z": 6},
                },
                "quality": "ok",
            }
        ],
    )

    evidence = project_series_competitive_evidence(tmp_path, entry, _catalog())
    team_maps = summarize_team_map_results(evidence.team_maps)
    team_rounds = summarize_team_round_results(evidence.team_rounds)
    player_stats = summarize_player_statistics(evidence.player_games)
    joined = join_ability_supplements(
        tuple(read_ability_supplements(tmp_path, entry)), evidence.ability_events
    )
    ability_rounds = summarize_ability_round_outcomes(joined.observations, evidence.team_rounds)

    assert len(team_maps) == 2
    assert {item.team_id: item.win_rate for item in team_maps} == {
        _TEAM_ONE: 1.0,
        _TEAM_TWO: 0.0,
    }
    assert len(team_rounds) == 2
    assert {item.side for item in team_rounds} == {"attacker", "defender"}
    assert len(player_stats) == 2
    stats_by_player = {item.player_id: item for item in player_stats}
    assert stats_by_player[_PLAYER_ONE].kills == 3
    assert stats_by_player[_PLAYER_ONE].plants == 1
    assert stats_by_player[_PLAYER_TWO].defuses == 1
    assert joined.matched_n == 1
    assert summarize_ability_usage(joined.observations)[0].location_n == 1
    assert ability_rounds.summaries[0].rounds_with_cast_n == 1
    assert ability_rounds.summaries[0].observed_round_win_rate == 1.0
