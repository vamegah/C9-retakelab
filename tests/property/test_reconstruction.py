"""Property-based reconstruction invariants (FR-32, NFR-9)."""

from dataclasses import asdict

from hypothesis import given
from hypothesis import strategies as st

from src.core.hashing import canonical_sha256
from src.core.reconstruction import reconstruct_feed_sessions
from tests.unit.test_reconstruction import SERIES_ID, _envelope, _event, _feed_event, _state


@given(st.integers())
def test_partial_state_explicit_value_overwrites_while_omitted_values_survive(
    score: int,
) -> None:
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
                            "teams": [{"id": "SYNTH-TEAM-1", "score": score}],
                        }
                    ],
                },
            ),
        ),
        _envelope(4, _feed_event("SYNTH-END", "ended")),
    ]

    (session,) = tuple(reconstruct_feed_sessions(records, series_id=SERIES_ID))

    assert session.series_state is not None
    games = session.series_state["games"]
    assert isinstance(games, list)
    assert games[0]["teams"][0] == {
        "id": "SYNTH-TEAM-1",
        "score": score,
        "alive": 4,
    }
    assert games[1]["id"] == "SYNTH-GAME-2"


def test_reconstruction_is_deterministic_across_one_hundred_runs() -> None:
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
        _envelope(3, _feed_event("SYNTH-END", "ended")),
    ]

    hashes = {
        canonical_sha256(asdict(tuple(reconstruct_feed_sessions(records, series_id=SERIES_ID))[0]))
        for _ in range(100)
    }

    assert len(hashes) == 1
