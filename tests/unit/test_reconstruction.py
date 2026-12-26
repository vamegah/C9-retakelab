"""Synthetic event reconstruction tests (FR-32)."""

from collections.abc import Mapping
from copy import deepcopy

import pytest

from src.core.errors import DataIntegrityError
from src.core.reconstruction import ReconstructionIssueReason, reconstruct_feed_sessions

SERIES_ID = "SYNTH-SERIES"


def _event(
    event_id: str,
    actor_type: str,
    action: str,
    target_type: str,
    target_id: str,
    *,
    state: Mapping[str, object] | None = None,
    full: bool = False,
    reverted_event_id: str | None = None,
) -> dict[str, object]:
    event: dict[str, object] = {
        "id": event_id,
        "type": f"{actor_type}-{action}-{target_type}",
        "actor": {"type": actor_type, "id": "SYNTH-ACTOR", "stateDelta": {}},
        "action": action,
        "target": {"type": target_type, "id": target_id, "stateDelta": {}},
        "seriesState": state,
        "seriesStateDelta": None,
        "includesFullState": full,
    }
    if reverted_event_id is not None:
        event["revertedEventId"] = reverted_event_id
    return event


def _feed_event(event_id: str, action: str) -> dict[str, object]:
    return _event(event_id, "grid", action, "feed", "SYNTH-FEED", full=True)


def _envelope(sequence: int, *events: dict[str, object]) -> dict[str, object]:
    return {
        "id": f"SYNTH-ENVELOPE-{sequence}",
        "correlationId": "SYNTH-CORRELATION",
        "occurredAt": "2026-01-01T00:00:00.000Z",
        "seriesId": SERIES_ID,
        "sequenceNumber": sequence,
        "events": list(events),
    }


def _state(score: int = 2) -> dict[str, object]:
    return {
        "id": SERIES_ID,
        "games": [
            {
                "id": "SYNTH-GAME-1",
                "teams": [{"id": "SYNTH-TEAM-1", "score": score, "alive": 4}],
            },
            {"id": "SYNTH-GAME-2", "teams": []},
        ],
    }


def test_partial_state_merges_by_id_and_preserves_missing_fields_not_zeroes() -> None:
    records = [
        _envelope(1, _feed_event("SYNTH-START", "started")),
        _envelope(
            2,
            _event(
                "SYNTH-FULL",
                "series",
                "updated",
                "series",
                SERIES_ID,
                state=_state(),
                full=True,
            ),
        ),
        _envelope(
            3,
            _event(
                "SYNTH-PARTIAL",
                "game",
                "updated",
                "game",
                "SYNTH-GAME-1",
                state={
                    "id": SERIES_ID,
                    "games": [
                        {
                            "id": "SYNTH-GAME-1",
                            "teams": [{"id": "SYNTH-TEAM-1", "score": 0}],
                        }
                    ],
                },
            ),
        ),
        _envelope(4, _feed_event("SYNTH-END", "ended")),
    ]

    (session,) = tuple(reconstruct_feed_sessions(records, series_id=SERIES_ID))

    assert session.state_complete is True
    assert session.series_state is not None
    assert session.event_ids == (
        "SYNTH-START",
        "SYNTH-FULL",
        "SYNTH-PARTIAL",
        "SYNTH-END",
    )
    assert session.state_event_ids == ("SYNTH-FULL", "SYNTH-PARTIAL")
    games = session.series_state["games"]
    assert isinstance(games, list)
    assert games[0]["teams"][0] == {"id": "SYNTH-TEAM-1", "score": 0, "alive": 4}
    assert games[1] == {"id": "SYNTH-GAME-2", "teams": []}


def test_reconstruction_does_not_mutate_input_feed_state() -> None:
    records = [
        _envelope(1, _feed_event("SYNTH-START", "started")),
        _envelope(
            2,
            _event(
                "SYNTH-FULL",
                "series",
                "updated",
                "series",
                SERIES_ID,
                state=_state(),
                full=True,
            ),
        ),
        _envelope(
            3,
            _event(
                "SYNTH-PARTIAL",
                "game",
                "updated",
                "game",
                "SYNTH-GAME-1",
                state={
                    "id": SERIES_ID,
                    "games": [
                        {
                            "id": "SYNTH-GAME-1",
                            "teams": [{"id": "SYNTH-TEAM-1", "score": 0}],
                        }
                    ],
                },
            ),
        ),
        _envelope(4, _feed_event("SYNTH-END", "ended")),
    ]
    original = deepcopy(records)

    tuple(reconstruct_feed_sessions(records, series_id=SERIES_ID))

    assert records == original


def test_sequence_reset_starts_an_independent_feed_session() -> None:
    records = [
        _envelope(1, _feed_event("SYNTH-START-1", "started")),
        _envelope(
            2,
            _event(
                "SYNTH-FULL-1",
                "series",
                "updated",
                "series",
                SERIES_ID,
                state=_state(),
                full=True,
            ),
        ),
        _envelope(3, _feed_event("SYNTH-END-1", "ended")),
        _envelope(1, _feed_event("SYNTH-START-2", "started")),
        _envelope(
            2,
            _event(
                "SYNTH-FULL-2",
                "series",
                "updated",
                "series",
                SERIES_ID,
                state={"id": SERIES_ID, "games": [{"id": "SYNTH-GAME-3", "teams": []}]},
                full=True,
            ),
        ),
        _envelope(3, _feed_event("SYNTH-END-2", "ended")),
    ]

    sessions = tuple(reconstruct_feed_sessions(records, series_id=SERIES_ID))

    assert [session.session_number for session in sessions] == [1, 2]
    assert [session.first_sequence_number for session in sessions] == [1, 1]
    assert sessions[0].series_state is not None
    assert sessions[0].state_event_ids == ("SYNTH-FULL-1",)
    assert sessions[1].state_event_ids == ("SYNTH-FULL-2",)
    assert sessions[1].series_state == {
        "id": SERIES_ID,
        "games": [{"id": "SYNTH-GAME-3", "teams": []}],
    }


def test_reversal_tracks_reverted_event_and_rolls_back_game_state() -> None:
    records = [
        _envelope(1, _feed_event("SYNTH-START", "started")),
        _envelope(
            2,
            _event(
                "SYNTH-GAME-START",
                "series",
                "started",
                "game",
                "SYNTH-GAME-1",
                state=_state(),
                full=True,
            ),
        ),
        _envelope(
            3,
            _event(
                "SYNTH-GAME-ROLLBACK",
                "series",
                "!started",
                "game",
                "SYNTH-GAME-1",
                reverted_event_id="SYNTH-GAME-START",
            ),
        ),
        _envelope(4, _feed_event("SYNTH-END", "ended")),
    ]

    (session,) = tuple(reconstruct_feed_sessions(records, series_id=SERIES_ID))

    assert session.reversed_event_ids == ("SYNTH-GAME-START",)
    assert session.rolled_back_game_ids == ("SYNTH-GAME-1",)
    assert session.state_event_ids == ()
    assert session.series_state is None
    assert session.state_complete is False
    assert ReconstructionIssueReason.STATE_REPLAY_REQUIRED in {
        issue.reason for issue in session.issues
    }


def test_unresolved_reversal_excludes_state_with_a_reason() -> None:
    records = [
        _envelope(1, _feed_event("SYNTH-START", "started")),
        _envelope(
            2,
            _event(
                "SYNTH-REVERSAL",
                "game",
                "!updated",
                "game",
                "SYNTH-GAME-1",
                reverted_event_id="SYNTH-UNKNOWN-EVENT",
            ),
        ),
        _envelope(3, _feed_event("SYNTH-END", "ended")),
    ]

    (session,) = tuple(reconstruct_feed_sessions(records, series_id=SERIES_ID))

    assert session.series_state is None
    assert ReconstructionIssueReason.UNRESOLVED_REVERSAL in {
        issue.reason for issue in session.issues
    }


def test_reversal_must_match_the_referenced_event_identity() -> None:
    records = [
        _envelope(1, _feed_event("SYNTH-START", "started")),
        _envelope(
            2,
            _event(
                "SYNTH-GAME-START",
                "series",
                "started",
                "game",
                "SYNTH-GAME-1",
                state=_state(),
                full=True,
            ),
        ),
        _envelope(
            3,
            _event(
                "SYNTH-MISMATCHED-ROLLBACK",
                "series",
                "!started",
                "game",
                "SYNTH-GAME-2",
                reverted_event_id="SYNTH-GAME-START",
            ),
        ),
        _envelope(4, _feed_event("SYNTH-END", "ended")),
    ]

    (session,) = tuple(reconstruct_feed_sessions(records, series_id=SERIES_ID))

    assert session.reversed_event_ids == ()
    assert session.rolled_back_game_ids == ()
    assert ReconstructionIssueReason.UNRESOLVED_REVERSAL in {
        issue.reason for issue in session.issues
    }


def test_full_snapshot_after_rollback_restores_state_and_provenance() -> None:
    records = [
        _envelope(1, _feed_event("SYNTH-START", "started")),
        _envelope(
            2,
            _event(
                "SYNTH-GAME-START",
                "series",
                "started",
                "game",
                "SYNTH-GAME-1",
                state=_state(),
                full=True,
            ),
        ),
        _envelope(
            3,
            _event(
                "SYNTH-GAME-ROLLBACK",
                "series",
                "!started",
                "game",
                "SYNTH-GAME-1",
                reverted_event_id="SYNTH-GAME-START",
            ),
        ),
        _envelope(
            4,
            _event(
                "SYNTH-RECOVERY-SNAPSHOT",
                "series",
                "updated",
                "series",
                SERIES_ID,
                state={"id": SERIES_ID, "games": [{"id": "SYNTH-GAME-2", "teams": []}]},
                full=True,
            ),
        ),
        _envelope(5, _feed_event("SYNTH-END", "ended")),
    ]

    (session,) = tuple(reconstruct_feed_sessions(records, series_id=SERIES_ID))

    assert session.state_complete is True
    assert session.state_event_ids == ("SYNTH-RECOVERY-SNAPSHOT",)
    assert session.series_state == {
        "id": SERIES_ID,
        "games": [{"id": "SYNTH-GAME-2", "teams": []}],
    }


def test_series_state_delta_is_merged_without_zero_filling() -> None:
    partial = _event(
        "SYNTH-DELTA",
        "game",
        "updated",
        "game",
        "SYNTH-GAME-1",
    )
    partial["seriesStateDelta"] = {
        "games": [{"id": "SYNTH-GAME-1", "teams": [{"id": "SYNTH-TEAM-1", "score": 0}]}]
    }
    records = [
        _envelope(1, _feed_event("SYNTH-START", "started")),
        _envelope(
            2,
            _event(
                "SYNTH-FULL",
                "series",
                "updated",
                "series",
                SERIES_ID,
                state=_state(),
                full=True,
            ),
        ),
        _envelope(3, partial),
        _envelope(4, _feed_event("SYNTH-END", "ended")),
    ]

    (session,) = tuple(reconstruct_feed_sessions(records, series_id=SERIES_ID))

    assert session.series_state is not None
    games = session.series_state["games"]
    assert isinstance(games, list)
    assert games[0]["teams"][0] == {"id": "SYNTH-TEAM-1", "score": 0, "alive": 4}


def test_actor_state_delta_is_applied_by_unique_entity_id() -> None:
    partial = _event(
        "SYNTH-ACTOR-DELTA",
        "player",
        "updated",
        "player",
        "SYNTH-TEAM-1",
    )
    partial["actor"] = {
        "type": "player",
        "id": "SYNTH-TEAM-1",
        "stateDelta": {"id": "SYNTH-TEAM-1", "score": 0},
    }
    records = [
        _envelope(1, _feed_event("SYNTH-START", "started")),
        _envelope(
            2,
            _event(
                "SYNTH-FULL",
                "series",
                "updated",
                "series",
                SERIES_ID,
                state=_state(),
                full=True,
            ),
        ),
        _envelope(3, partial),
        _envelope(4, _feed_event("SYNTH-END", "ended")),
    ]

    (session,) = tuple(reconstruct_feed_sessions(records, series_id=SERIES_ID))

    assert session.series_state is not None
    games = session.series_state["games"]
    assert isinstance(games, list)
    assert games[0]["teams"][0] == {"id": "SYNTH-TEAM-1", "score": 0, "alive": 4}


def test_missing_feed_end_is_recorded_without_discarding_final_state() -> None:
    records = [
        _envelope(1, _feed_event("SYNTH-START", "started")),
        _envelope(
            2,
            _event(
                "SYNTH-FULL",
                "series",
                "updated",
                "series",
                SERIES_ID,
                state=_state(),
                full=True,
            ),
        ),
    ]

    (session,) = tuple(reconstruct_feed_sessions(records, series_id=SERIES_ID))

    assert session.feed_ended is False
    assert session.state_complete is True
    assert ReconstructionIssueReason.MISSING_FEED_END in {issue.reason for issue in session.issues}


def test_event_type_must_match_actor_action_target_contract() -> None:
    invalid = _event(
        "SYNTH-EVENT",
        "game",
        "updated-game",
        "game",
        "SYNTH-GAME-1",
    )
    invalid["type"] = "invalid-event-type"

    with pytest.raises(DataIntegrityError, match="type"):
        tuple(
            reconstruct_feed_sessions(
                [_envelope(1, _feed_event("SYNTH-START", "started")), _envelope(2, invalid)],
                series_id=SERIES_ID,
            )
        )
