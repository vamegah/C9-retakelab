"""Source-file and GRID identity provenance for competition metrics (FR-33)."""

import re
from dataclasses import dataclass

from src.core.errors import ValidationError
from src.core.hashing import canonical_sha256

_SHA256 = re.compile(r"[0-9a-f]{64}\Z")


@dataclass(frozen=True, order=True)
class SourceDigest:
    source: str
    sha256: str

    def __post_init__(self) -> None:
        if (
            not isinstance(self.source, str)
            or not self.source
            or self.source.strip() != self.source
        ):
            raise ValidationError("source: must be non-empty text")
        if not isinstance(self.sha256, str) or not _SHA256.fullmatch(self.sha256):
            raise ValidationError("sha256: must be a lowercase SHA-256 digest")


@dataclass(frozen=True)
class MetricProvenance:
    series_id: str
    game_id: str
    session: str
    event_ids: tuple[str, ...]
    source_digests: tuple[SourceDigest, ...]

    def __post_init__(self) -> None:
        for field_name in ("series_id", "game_id", "session"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value or value.strip() != value:
                raise ValidationError(f"{field_name}: must be non-empty text")
        if not self.event_ids or any(
            not isinstance(event_id, str) or not event_id or event_id.strip() != event_id
            for event_id in self.event_ids
        ):
            raise ValidationError("event_ids: at least one source event id is required")
        if len(set(self.event_ids)) != len(self.event_ids):
            raise ValidationError("event_ids: duplicate source event ids are not allowed")
        if not self.source_digests or any(
            not isinstance(digest, SourceDigest) for digest in self.source_digests
        ):
            raise ValidationError("source_digests: at least one source digest is required")
        if len({digest.source for digest in self.source_digests}) != len(self.source_digests):
            raise ValidationError("source_digests: source roles must be unique")

    @property
    def source_dataset_sha256(self) -> str:
        """Fingerprint the exact raw source files used; this is not an NFR-6 Dataset hash."""
        return canonical_sha256(
            {
                "source_digests": [
                    {"source": digest.source, "sha256": digest.sha256}
                    for digest in sorted(self.source_digests)
                ]
            }
        )


def sort_provenance(
    values: set[MetricProvenance],
) -> tuple[MetricProvenance, ...]:
    return tuple(
        sorted(
            values,
            key=lambda item: (
                item.series_id,
                item.game_id,
                item.session,
                item.event_ids,
                item.source_digests,
            ),
        )
    )
