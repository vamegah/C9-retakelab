"""SQLite dataset store for ``dataset_registry``, ``rounds`` and ``buy_records`` (FR-4).

All statements are static and parameterized (NFR-10). Rows read back are
validated again with the record models, so a row edited in the database is
reported as a ``DataIntegrityError`` and never served.
"""

import sqlite3
from typing import Any, Final

from src.core.datasets import Dataset, parse_buy_records, parse_header, parse_rounds
from src.core.errors import NotFoundError
from src.core.records import DatasetHeader

_HEADER_COLUMNS: Final = (
    "dataset_id",
    "schema_version",
    "sha256",
    "row_count",
    "synthetic",
    "created_at",
    "source",
)

_INSERT_HEADER: Final = (
    "INSERT INTO dataset_registry "
    "(dataset_id, schema_version, sha256, row_count, synthetic, created_at, source) "
    "VALUES (?, ?, ?, ?, ?, ?, ?)"
)
_SELECT_HEADER: Final = (
    "SELECT dataset_id, schema_version, sha256, row_count, synthetic, created_at, source "
    "FROM dataset_registry WHERE dataset_id = ?"
)
_INSERT_ROUND: Final = (
    "INSERT INTO rounds (dataset_id, round_id, series_id, round_number, opponent_id, map, site, "
    "spike_planted, plant_time_sec, round_time_sec, attackers_alive_at_plant, "
    "defenders_alive_at_plant, defuse_kits, utility_smoke, utility_flash, utility_recon, "
    "utility_molly, ultimates_available, plant_cluster, plant_x, plant_y, retake_won, synthetic) "
    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)
_SELECT_ROUNDS: Final = (
    "SELECT round_id, series_id, round_number, opponent_id, map, site, spike_planted, "
    "plant_time_sec, round_time_sec, attackers_alive_at_plant, defenders_alive_at_plant, "
    "defuse_kits, utility_smoke, utility_flash, utility_recon, utility_molly, "
    "ultimates_available, plant_cluster, plant_x, plant_y, retake_won, synthetic "
    "FROM rounds WHERE dataset_id = ? ORDER BY round_id"
)
_INSERT_BUY: Final = (
    "INSERT INTO buy_records (dataset_id, round_id, credits_spent, credits_remaining, "
    "bought_smoke, bought_flash, bought_recon, bought_molly) VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
)
_SELECT_BUYS: Final = (
    "SELECT round_id, credits_spent, credits_remaining, bought_smoke, bought_flash, "
    "bought_recon, bought_molly FROM buy_records WHERE dataset_id = ? ORDER BY round_id"
)


def _flag(value: Any) -> Any:
    """Map SQLite 0/1 to bool; leave anything else for the record model to reject."""
    if value == 0 and isinstance(value, int):
        return False
    if value == 1 and isinstance(value, int):
        return True
    return value


class DatasetStore:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def find_header(self, dataset_id: str) -> DatasetHeader | None:
        row = self._connection.execute(_SELECT_HEADER, (dataset_id,)).fetchone()
        if row is None:
            return None
        raw = dict(zip(_HEADER_COLUMNS, row, strict=True))
        raw["synthetic"] = _flag(raw["synthetic"])
        return parse_header(raw)

    def insert_dataset(self, dataset: Dataset) -> None:
        """Insert the header and every row. The caller owns the transaction."""
        header = dataset.header
        self._connection.execute(
            _INSERT_HEADER,
            (
                header.dataset_id,
                header.schema_version,
                header.sha256,
                header.row_count,
                int(header.synthetic),
                header.created_at,
                header.source,
            ),
        )
        self._connection.executemany(
            _INSERT_ROUND,
            [
                (
                    header.dataset_id,
                    record.round_id,
                    record.series_id,
                    record.round_number,
                    record.opponent_id,
                    record.map,
                    record.site,
                    int(record.spike_planted),
                    record.plant_time_sec,
                    record.round_time_sec,
                    record.attackers_alive_at_plant,
                    record.defenders_alive_at_plant,
                    record.defuse_kits,
                    record.utility_remaining.smoke,
                    record.utility_remaining.flash,
                    record.utility_remaining.recon,
                    record.utility_remaining.molly,
                    record.ultimates_available,
                    record.plant_cluster,
                    record.plant_x,
                    record.plant_y,
                    int(record.retake_won),
                    int(record.synthetic),
                )
                for record in dataset.rounds
            ],
        )
        self._connection.executemany(
            _INSERT_BUY,
            [
                (
                    header.dataset_id,
                    buy.round_id,
                    buy.credits_spent,
                    buy.credits_remaining,
                    buy.utility_bought.smoke,
                    buy.utility_bought.flash,
                    buy.utility_bought.recon,
                    buy.utility_bought.molly,
                )
                for buy in dataset.buy_records
            ],
        )

    def load_dataset(self, dataset_id: str) -> Dataset:
        """Read the stored dataset. Checksum verification is the caller's next step."""
        header = self.find_header(dataset_id)
        if header is None:
            raise NotFoundError(
                f"dataset {dataset_id!r} is not in the database",
                remediation="Ingest it first: python -m src.cli ingest --source fixture "
                f"--dataset-id {dataset_id}",
            )
        round_rows = [
            {
                "round_id": row[0],
                "series_id": row[1],
                "round_number": row[2],
                "opponent_id": row[3],
                "map": row[4],
                "site": row[5],
                "spike_planted": _flag(row[6]),
                "plant_time_sec": row[7],
                "round_time_sec": row[8],
                "attackers_alive_at_plant": row[9],
                "defenders_alive_at_plant": row[10],
                "defuse_kits": row[11],
                "utility_remaining": {
                    "smoke": row[12],
                    "flash": row[13],
                    "recon": row[14],
                    "molly": row[15],
                },
                "ultimates_available": row[16],
                "plant_cluster": row[17],
                "plant_x": row[18],
                "plant_y": row[19],
                "retake_won": _flag(row[20]),
                "synthetic": _flag(row[21]),
            }
            for row in self._connection.execute(_SELECT_ROUNDS, (dataset_id,))
        ]
        buy_rows = [
            {
                "round_id": row[0],
                "credits_spent": row[1],
                "credits_remaining": row[2],
                "utility_bought": {
                    "smoke": row[3],
                    "flash": row[4],
                    "recon": row[5],
                    "molly": row[6],
                },
            }
            for row in self._connection.execute(_SELECT_BUYS, (dataset_id,))
        ]
        return Dataset(
            header=header,
            rounds=parse_rounds(round_rows),
            buy_records=parse_buy_records(buy_rows),
        )
