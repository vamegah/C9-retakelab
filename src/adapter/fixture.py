"""Bundled fixture source (v1 FR-1, v2 FR-1).

``read_fixture`` parses and self-verifies a fixture file. ``FixtureAdapter``
serves its records only after the file has also been verified against the
dataset registry.
"""

import json
from pathlib import Path
from typing import Any

from src.adapter.registry import DatasetRegistry
from src.core.datasets import Dataset, parse_dataset_document
from src.core.errors import ConfigError, DataIntegrityError, NotFoundError
from src.core.records import BuyRecord, RoundRecord, SeriesRef


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise DataIntegrityError(f"fixture: duplicate JSON key {key!r}", field=key)
        result[key] = value
    return result


def read_fixture(path: Path) -> Dataset:
    """Read a ``{header, rounds, buy_records}`` file and verify it against its own header."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise NotFoundError(
            f"fixture file {path} does not exist",
            remediation="Set fixture_path (C9_FIXTURE_PATH) to the bundled fixture file.",
        ) from exc
    except UnicodeDecodeError as exc:
        raise DataIntegrityError(f"fixture {path.name}: not valid UTF-8", field="document") from exc
    except OSError as exc:
        raise ConfigError(f"fixture_path: cannot read {path}: {exc.strerror}") from exc
    try:
        document = json.loads(text, object_pairs_hook=_reject_duplicate_keys)
    except json.JSONDecodeError as exc:
        raise DataIntegrityError(
            f"fixture {path.name}: not valid JSON ({exc.msg}, line {exc.lineno})",
            field="document",
        ) from exc
    return parse_dataset_document(document)


class FixtureAdapter:
    """The three v1 data-contract methods over the registry-verified fixture."""

    def __init__(self, fixture_path: Path, registry: DatasetRegistry) -> None:
        self._fixture_path = fixture_path
        self._registry = registry
        self._dataset: Dataset | None = None

    def _verified(self) -> Dataset:
        if self._dataset is None:
            dataset = read_fixture(self._fixture_path)
            self._registry.verify(dataset)
            self._dataset = dataset
        return self._dataset

    def list_series(self, league: str, season: str) -> list[SeriesRef]:
        """List every series in the fixture.

        The fixture carries no league or season, so both arguments are accepted
        for contract compatibility and do not filter the result (ADR-0001).
        """
        series_ids = sorted({record.series_id for record in self._verified().rounds})
        return [SeriesRef(series_id=series_id) for series_id in series_ids]

    def get_rounds(self, series_id: str) -> list[RoundRecord]:
        rounds = [record for record in self._verified().rounds if record.series_id == series_id]
        if not rounds:
            raise NotFoundError(f"series {series_id!r} is not in the fixture dataset")
        return sorted(rounds, key=lambda record: record.round_number)

    def get_economy(self, series_id: str) -> list[BuyRecord]:
        order = {record.round_id: record.round_number for record in self.get_rounds(series_id)}
        buys = [buy for buy in self._verified().buy_records if buy.round_id in order]
        return sorted(buys, key=lambda buy: order[buy.round_id])
