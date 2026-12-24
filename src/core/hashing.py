"""Canonical JSON serialization and SHA-256 helpers (NFR-6, NFR-9).

The canonical form sorts object keys, uses no insignificant whitespace, keeps
non-ASCII characters as UTF-8, and rejects NaN and infinity. Two values that are
equal as JSON documents therefore always produce the same bytes and hash.
"""

import hashlib
import json

from src.core.errors import ValidationError


def canonical_json(value: object) -> str:
    try:
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"value has no canonical JSON form: {exc}") from exc


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_sha256(value: object) -> str:
    try:
        encoded = canonical_json(value).encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValidationError(f"value has no canonical JSON form: {exc}") from exc
    return sha256_hex(encoded)
