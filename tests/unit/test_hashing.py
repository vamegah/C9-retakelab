import hashlib

import pytest

from src.core.errors import ValidationError
from src.core.hashing import canonical_json, canonical_sha256, sha256_hex


def test_canonical_json_sorts_keys_and_drops_whitespace() -> None:
    assert canonical_json({"b": 1, "a": [1, 2, {"d": None, "c": True}]}) == (
        '{"a":[1,2,{"c":true,"d":null}],"b":1}'
    )


def test_canonical_json_is_independent_of_key_insertion_order() -> None:
    assert canonical_json({"x": 1, "y": 2}) == canonical_json({"y": 2, "x": 1})


def test_canonical_json_keeps_list_order_and_distinguishes_int_from_float() -> None:
    assert canonical_json([2, 1]) != canonical_json([1, 2])
    assert canonical_json({"v": 30}) == '{"v":30}'
    assert canonical_json({"v": 30.0}) == '{"v":30.0}'


def test_canonical_json_keeps_non_ascii_text_as_utf8() -> None:
    assert canonical_json({"map": "Ünïcode"}) == '{"map":"Ünïcode"}'


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_canonical_json_rejects_non_finite_numbers(value: float) -> None:
    with pytest.raises(ValidationError, match="no canonical JSON form"):
        canonical_json({"v": value})


def test_canonical_json_rejects_values_json_cannot_represent() -> None:
    with pytest.raises(ValidationError):
        canonical_json({"v": {1, 2}})
    with pytest.raises(ValidationError):
        canonical_json({1: "a", "b": "c"})


def test_sha256_hex_matches_the_published_test_vector() -> None:
    assert sha256_hex(b"abc") == (
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )


def test_canonical_sha256_hashes_the_utf8_canonical_form() -> None:
    expected = hashlib.sha256('{"a":"é","b":[1,2]}'.encode()).hexdigest()

    assert canonical_sha256({"b": [1, 2], "a": "é"}) == expected


def test_canonical_sha256_rejects_text_that_is_not_valid_utf8() -> None:
    with pytest.raises(ValidationError):
        canonical_sha256({"v": "\ud800"})
