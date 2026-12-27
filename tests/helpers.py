"""Shared builders and an in-process ASGI driver for the test suite.

All data built here is synthetic test input and is labelled as such.
"""

import asyncio
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.core.datasets import compute_dataset_sha256, parse_buy_records, parse_rounds
from src.core.records import SCHEMA_VERSION
from src.service.config import Settings

REPO_ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = REPO_ROOT / "migrations"

CREATED_AT = "2026-12-23T00:00:00Z"
SOURCE = "SYNTHETIC test data built by tests/helpers.py"
FIXED_NOW = "2026-12-23T12:00:00Z"


def fixed_now() -> str:
    return FIXED_NOW


def make_round(index: int, **overrides: Any) -> dict[str, Any]:
    series = index // 4 + 1
    row: dict[str, Any] = {
        "round_id": f"T-S{series:02d}-R{index % 4 + 1:02d}",
        "series_id": f"T-S{series:02d}",
        "round_number": index % 4 + 1,
        "opponent_id": f"T-OPP-{series % 2 + 1}",
        "map": "Ascent",
        "site": "A" if index % 2 == 0 else "B",
        "spike_planted": True,
        "plant_time_sec": 40.5 + index,
        "round_time_sec": 70.0 + index,
        "attackers_alive_at_plant": index % 5 + 1,
        "defenders_alive_at_plant": 3,
        "defuse_kits": index % 3,
        "utility_remaining": {"smoke": 1, "flash": index % 5, "recon": 0, "molly": 2},
        "ultimates_available": index % 2,
        "plant_cluster": None,
        "plant_x": None if index % 3 == 0 else 0.25,
        "plant_y": None if index % 3 == 0 else 0.75,
        "retake_won": index % 2 == 0,
        "synthetic": True,
    }
    row.update(overrides)
    return row


def make_buy(round_row: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "round_id": round_row["round_id"],
        "credits_spent": 1500,
        "credits_remaining": 900,
        "utility_bought": {"smoke": 1, "flash": 2, "recon": 0, "molly": 1},
    }
    row.update(overrides)
    return row


def make_document(
    n: int = 6,
    *,
    dataset_id: str = "unit-synthetic",
    rounds: list[dict[str, Any]] | None = None,
    buy_records: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build a self-consistent ``{header, rounds, buy_records}`` document."""
    round_rows = rounds if rounds is not None else [make_round(i) for i in range(n)]
    buy_rows = buy_records if buy_records is not None else [make_buy(row) for row in round_rows]
    header = {
        "dataset_id": dataset_id,
        "schema_version": SCHEMA_VERSION,
        "sha256": compute_dataset_sha256(parse_rounds(round_rows), parse_buy_records(buy_rows)),
        "row_count": len(round_rows),
        "synthetic": True,
        "created_at": CREATED_AT,
        "source": SOURCE,
    }
    return {"header": header, "rounds": round_rows, "buy_records": buy_rows}


def write_document(path: Path, document: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=1), encoding="utf-8", newline="\n")
    return path


def settings_values(root: Path, **overrides: Any) -> dict[str, Any]:
    """Setting values that keep every file of one test under ``root``."""
    values: dict[str, Any] = {
        "dataset_id": "unit-synthetic",
        "fixture_path": (root / "fixtures" / "rounds.json").as_posix(),
        "registry_path": (root / "data" / "registry.json").as_posix(),
        "database_path": (root / "var" / "retakelab.db").as_posix(),
        "migrations_dir": MIGRATIONS_DIR.as_posix(),
        "log_file": (root / "var" / "log" / "retakelab.jsonl").as_posix(),
    }
    values.update(overrides)
    return values


def make_settings(root: Path, **overrides: Any) -> Settings:
    return Settings(**settings_values(root, **overrides))


def write_fixture(settings: Settings, n: int = 12, **document_overrides: Any) -> dict[str, Any]:
    """Write a valid synthetic fixture for ``settings`` and return its document."""
    document = make_document(n, dataset_id=settings.dataset_id, **document_overrides)
    write_document(settings.fixture_path, document)
    return document


@dataclass(frozen=True)
class AsgiResponse:
    status: int
    headers: dict[str, str]
    body: bytes
    raised: BaseException | None

    def json(self) -> Any:
        return json.loads(self.body.decode("utf-8"))


async def _request(
    app: Any,
    method: str,
    path: str,
    headers: dict[str, str] | None = None,
    body: bytes = b"",
) -> AsgiResponse:
    extra_headers = [
        (name.lower().encode("latin-1"), value.encode("latin-1"))
        for name, value in (headers or {}).items()
    ]
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "root_path": "",
        "headers": [(b"host", b"testserver"), *extra_headers],
        "client": ("127.0.0.1", 50000),
        "server": ("testserver", 80),
        "state": {},
    }
    sent: list[dict[str, Any]] = []
    delivered = False

    async def receive() -> dict[str, Any]:
        nonlocal delivered
        if not delivered:
            delivered = True
            return {"type": "http.request", "body": body, "more_body": False}
        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    raised: BaseException | None = None
    try:
        await app(scope, receive, send)
    except Exception as exc:
        raised = exc  # handed to the test through AsgiResponse.raised
    starts = [message for message in sent if message["type"] == "http.response.start"]
    if not starts:
        raise RuntimeError(f"{method} {path} produced no response") from raised
    start = starts[0]
    body = b"".join(
        message.get("body", b"") for message in sent if message["type"] == "http.response.body"
    )
    headers = {
        key.decode("latin-1").lower(): value.decode("latin-1") for key, value in start["headers"]
    }
    return AsgiResponse(status=start["status"], headers=headers, body=body, raised=raised)


async def _run(app: Any, requests: list[tuple[Any, ...]]) -> list[AsgiResponse]:
    receive_queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
    startup = asyncio.Event()
    shutdown = asyncio.Event()
    failures: list[str] = []

    async def send(message: dict[str, Any]) -> None:
        if message["type"].endswith(".failed"):
            failures.append(str(message.get("message", "")))
        if message["type"].startswith("lifespan.startup"):
            startup.set()
        if message["type"].startswith("lifespan.shutdown"):
            shutdown.set()

    lifespan = asyncio.create_task(
        app({"type": "lifespan", "asgi": {"version": "3.0"}, "state": {}}, receive_queue.get, send)
    )
    await receive_queue.put({"type": "lifespan.startup"})
    started = asyncio.create_task(startup.wait())
    await asyncio.wait({started, lifespan}, return_when=asyncio.FIRST_COMPLETED)
    if not startup.is_set():
        started.cancel()
        await lifespan
        raise RuntimeError("lifespan ended before startup completed")
    if failures:
        await lifespan
        raise RuntimeError(f"lifespan startup failed: {failures[0]}")
    try:
        return [await _request(app, *request) for request in requests]
    finally:
        await receive_queue.put({"type": "lifespan.shutdown"})
        await shutdown.wait()
        await lifespan


def call_app(app: Any, *requests: tuple[Any, ...]) -> list[AsgiResponse]:
    """Run the app's lifespan, send each request in order, and shut down.

    A request is ``(method, path)``, ``(method, path, headers)``, or
    ``(method, path, headers, body)``.
    """
    return asyncio.run(_run(app, list(requests)))
