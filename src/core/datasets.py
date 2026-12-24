"""Dataset parsing, checksum, and verification (NFR-6, FR-1, FR-2).

The dataset checksum is the SHA-256 of the canonical JSON of the validated
records, ordered by ``round_id``. It excludes the header, so the header can
carry the checksum, and it does not depend on file formatting, key order, row
order, or line endings.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final, TypeVar

from pydantic import ValidationError as PydanticValidationError

from src.core.errors import DataIntegrityError
from src.core.hashing import canonical_sha256
from src.core.records import SCHEMA_VERSION, BuyRecord, DatasetHeader, Record, RoundRecord

DOCUMENT_KEYS: Final = frozenset({"header", "rounds", "buy_records"})

_RecordT = TypeVar("_RecordT", bound=Record)


@dataclass(frozen=True)
class Dataset:
    header: DatasetHeader
    rounds: tuple[RoundRecord, ...]
    buy_records: tuple[BuyRecord, ...]


def _first_error(exc: PydanticValidationError) -> tuple[str, str]:
    errors = exc.errors(include_url=False, include_context=False, include_input=False)
    first = errors[0]
    field = ".".join(str(part) for part in first["loc"])
    message = str(first["msg"])
    if len(errors) > 1:
        message = f"{message} (+{len(errors) - 1} more error(s) in this row)"
    return field, message


def _parse_rows(raw: object, section: str, model: type[_RecordT]) -> tuple[_RecordT, ...]:
    if not isinstance(raw, list):
        raise DataIntegrityError(f"{section}: expected a list of rows", field=section)
    rows: list[_RecordT] = []
    for index, row in enumerate(raw):
        if not isinstance(row, Mapping):
            raise DataIntegrityError(
                f"{section}[{index}]: expected an object", row_index=index, field=section
            )
        try:
            rows.append(model.model_validate(dict(row)))
        except PydanticValidationError as exc:
            field, message = _first_error(exc)
            location = f"{section}[{index}].{field}" if field else f"{section}[{index}]"
            raise DataIntegrityError(
                f"{location}: {message}", row_index=index, field=field or section
            ) from exc
    return tuple(rows)


def parse_header(raw: object) -> DatasetHeader:
    if not isinstance(raw, Mapping):
        raise DataIntegrityError("header: expected an object", field="header")
    try:
        return DatasetHeader.model_validate(dict(raw))
    except PydanticValidationError as exc:
        field, message = _first_error(exc)
        location = f"header.{field}" if field else "header"
        raise DataIntegrityError(f"{location}: {message}", field=field or "header") from exc


def parse_rounds(raw: object) -> tuple[RoundRecord, ...]:
    return _parse_rows(raw, "rounds", RoundRecord)


def parse_buy_records(raw: object) -> tuple[BuyRecord, ...]:
    return _parse_rows(raw, "buy_records", BuyRecord)


def check_relations(rounds: Sequence[RoundRecord], buy_records: Sequence[BuyRecord]) -> None:
    """Reject duplicate keys and buy records that reference no round."""
    round_ids: set[str] = set()
    positions: set[tuple[str, int]] = set()
    for index, record in enumerate(rounds):
        if record.round_id in round_ids:
            raise DataIntegrityError(
                f"rounds[{index}].round_id: duplicate round_id {record.round_id!r}",
                row_index=index,
                field="round_id",
            )
        round_ids.add(record.round_id)
        position = (record.series_id, record.round_number)
        if position in positions:
            raise DataIntegrityError(
                f"rounds[{index}].round_number: duplicate round_number "
                f"{record.round_number} in series {record.series_id!r}",
                row_index=index,
                field="round_number",
            )
        positions.add(position)
    bought: set[str] = set()
    for index, buy in enumerate(buy_records):
        if buy.round_id not in round_ids:
            raise DataIntegrityError(
                f"buy_records[{index}].round_id: no round with round_id {buy.round_id!r}",
                row_index=index,
                field="round_id",
            )
        if buy.round_id in bought:
            raise DataIntegrityError(
                f"buy_records[{index}].round_id: duplicate round_id {buy.round_id!r}",
                row_index=index,
                field="round_id",
            )
        bought.add(buy.round_id)


def compute_dataset_sha256(rounds: Iterable[RoundRecord], buy_records: Iterable[BuyRecord]) -> str:
    return canonical_sha256(
        {
            "rounds": [
                record.model_dump(mode="json")
                for record in sorted(rounds, key=lambda item: item.round_id)
            ],
            "buy_records": [
                record.model_dump(mode="json")
                for record in sorted(buy_records, key=lambda item: item.round_id)
            ],
        }
    )


def verify_dataset(dataset: Dataset, *, expected_schema_version: str = SCHEMA_VERSION) -> None:
    """Raise ``DataIntegrityError`` unless the header matches the records."""
    header = dataset.header
    if header.schema_version != expected_schema_version:
        raise DataIntegrityError(
            f"dataset {header.dataset_id!r}: schema_version {header.schema_version!r} "
            f"does not match the supported version {expected_schema_version!r}",
            field="schema_version",
        )
    if header.row_count != len(dataset.rounds):
        raise DataIntegrityError(
            f"dataset {header.dataset_id!r}: row_count {header.row_count} "
            f"does not match {len(dataset.rounds)} round rows",
            field="row_count",
        )
    for index, record in enumerate(dataset.rounds):
        if record.synthetic != header.synthetic:
            raise DataIntegrityError(
                f"rounds[{index}].synthetic: {record.synthetic} does not match "
                f"the dataset synthetic flag {header.synthetic}",
                row_index=index,
                field="synthetic",
            )
    check_relations(dataset.rounds, dataset.buy_records)
    actual = compute_dataset_sha256(dataset.rounds, dataset.buy_records)
    if actual != header.sha256:
        raise DataIntegrityError(
            f"dataset {header.dataset_id!r}: sha256 mismatch "
            f"(header {header.sha256}, computed {actual})",
            field="sha256",
        )


def verify_registration(dataset: Dataset, entry: DatasetHeader) -> None:
    """Raise unless ``dataset`` is exactly the dataset recorded by ``entry``."""
    header = dataset.header
    for name in DatasetHeader.model_fields:
        if getattr(header, name) != getattr(entry, name):
            raise DataIntegrityError(
                f"dataset {entry.dataset_id!r}: {name} {getattr(header, name)!r} "
                f"does not match the registry value {getattr(entry, name)!r}",
                field=name,
            )
    verify_dataset(dataset)


def parse_dataset_document(raw: object) -> Dataset:
    """Parse and verify a complete ``{header, rounds, buy_records}`` document."""
    if not isinstance(raw, Mapping):
        raise DataIntegrityError("dataset document: expected an object", field="document")
    keys = {str(key) for key in raw}
    missing = sorted(DOCUMENT_KEYS - keys)
    if missing:
        raise DataIntegrityError(
            f"dataset document: missing section {missing[0]!r}", field=missing[0]
        )
    unknown = sorted(keys - DOCUMENT_KEYS)
    if unknown:
        raise DataIntegrityError(
            f"dataset document: unknown section {unknown[0]!r}", field=unknown[0]
        )
    dataset = Dataset(
        header=parse_header(raw["header"]),
        rounds=parse_rounds(raw["rounds"]),
        buy_records=parse_buy_records(raw["buy_records"]),
    )
    verify_dataset(dataset)
    return dataset
