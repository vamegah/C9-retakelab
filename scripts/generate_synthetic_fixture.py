#!/usr/bin/env python3
"""Generate the SYNTHETIC development fixture from data/parameters.json.

The output is a pure function of the ``synthetic_fixture`` parameters: the same
parameters always produce the same bytes on every supported Python version and
platform. Only ``random.Random.random()`` and integer or exactly rounded
arithmetic are used, so no library-dependent rounding can change a value.

The data is invented. It is labelled synthetic in the header and in every row,
and must never be presented as real match data.

Usage (from the repository root):
    python scripts/generate_synthetic_fixture.py            # write the fixture
    python scripts/generate_synthetic_fixture.py --check    # compare, do not write
"""

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.datasets import (  # noqa: E402
    compute_dataset_sha256,
    parse_buy_records,
    parse_dataset_document,
    parse_rounds,
)
from src.core.records import SCHEMA_VERSION  # noqa: E402

DEFAULT_PARAMETERS = ROOT / "data" / "parameters.json"
DEFAULT_OUTPUT = ROOT / "data" / "fixtures" / "rounds_sample.json"
UTILITY_TYPES = ("smoke", "flash", "recon", "molly")


def load_generator_parameters(path: Path) -> dict[str, Any]:
    document = json.loads(path.read_text(encoding="utf-8"))
    entry = document["parameters"]["synthetic_fixture"]
    if entry["source"] != "design" or not entry["rationale"]:
        raise ValueError("synthetic_fixture must be a design parameter with a rationale")
    value: dict[str, Any] = entry["value"]
    return value


def _below(rng: random.Random, bound: int) -> int:
    """Uniform integer in ``[0, bound)`` using only ``random()``."""
    return int(rng.random() * bound)


def _between(rng: random.Random, low: int, high: int) -> int:
    return low + _below(rng, high - low + 1)


def _weighted_index(rng: random.Random, weights: list[int]) -> int:
    ticket = _below(rng, sum(weights))
    for index, weight in enumerate(weights):
        if ticket < weight:
            return index
        ticket -= weight
    raise AssertionError("weights must be positive integers")


def _win_permille(spec: dict[str, int], row: dict[str, Any]) -> int:
    utility = row["utility_remaining"]
    score = (
        spec["base"]
        + spec["per_attacker_alive"] * row["attackers_alive_at_plant"]
        + spec["per_defender_alive"] * row["defenders_alive_at_plant"]
        + spec["per_defuse_kit"] * row["defuse_kits"]
        + spec["per_smoke"] * utility["smoke"]
        + spec["per_flash"] * utility["flash"]
        + spec["per_recon"] * utility["recon"]
        + spec["per_molly"] * utility["molly"]
        + spec["per_ultimate"] * row["ultimates_available"]
    )
    return max(spec["min"], min(spec["max"], score))


def build_document(parameters: dict[str, Any]) -> dict[str, Any]:
    """Return the complete ``{header, rounds, buy_records}`` fixture document."""
    rng = random.Random(parameters["seed"])  # nosec B311 - synthetic data, not security
    maps = parameters["maps"]
    utility_max = parameters["utility_max"]
    plant_time = parameters["plant_time_sec"]
    jitter = parameters["plant_spot_jitter"]
    rounds: list[dict[str, Any]] = []
    buy_records: list[dict[str, Any]] = []

    for series_number in range(1, parameters["series_count"] + 1):
        series_id = f"SYN-S{series_number:03d}"
        game_map = maps[(series_number - 1) % len(maps)]
        opponent_id = f"SYN-OPP-{_between(rng, 1, parameters['opponent_count']):02d}"
        for round_number in range(1, parameters["rounds_per_series"] + 1):
            round_id = f"{series_id}-R{round_number:02d}"
            site = game_map["sites"][_below(rng, len(game_map["sites"]))]
            defenders = 1 + _weighted_index(rng, parameters["defenders_alive_weights"])
            planted_at = round(
                plant_time["min"] + rng.random() * (plant_time["max"] - plant_time["min"]), 1
            )
            row: dict[str, Any] = {
                "round_id": round_id,
                "series_id": series_id,
                "round_number": round_number,
                "opponent_id": opponent_id,
                "map": game_map["name"],
                "site": site,
                "spike_planted": True,
                "plant_time_sec": planted_at,
                "round_time_sec": round(
                    planted_at + rng.random() * parameters["post_plant_sec_max"], 1
                ),
                "attackers_alive_at_plant": 1
                + _weighted_index(rng, parameters["attackers_alive_weights"]),
                "defenders_alive_at_plant": defenders,
                "defuse_kits": _between(rng, 0, defenders),
                "utility_remaining": {
                    name: _between(rng, 0, utility_max[name]) for name in UTILITY_TYPES
                },
                "ultimates_available": _between(rng, 0, parameters["ultimates_max"]),
                "plant_cluster": None,
                "plant_x": None,
                "plant_y": None,
                "retake_won": False,
                "synthetic": True,
            }
            if _below(rng, 1000) >= parameters["coordinates_missing_permille"]:
                center_x, center_y = parameters["site_centers"][site]
                offsets = parameters["plant_spot_offsets"]
                offset_x, offset_y = offsets[_below(rng, len(offsets))]
                row["plant_x"] = round(center_x + offset_x + (rng.random() - 0.5) * jitter, 3)
                row["plant_y"] = round(center_y + offset_y + (rng.random() - 0.5) * jitter, 3)
            win_permille = _win_permille(parameters["retake_win_permille"], row)
            row["retake_won"] = _below(rng, 1000) < win_permille
            rounds.append(row)
            buy_records.append(
                {
                    "round_id": round_id,
                    "credits_spent": parameters["credits_step"]
                    * _between(rng, 0, parameters["credits_spent_steps_max"]),
                    "credits_remaining": parameters["credits_step"]
                    * _between(rng, 0, parameters["credits_remaining_steps_max"]),
                    "utility_bought": {
                        name: _between(rng, 0, utility_max[name]) for name in UTILITY_TYPES
                    },
                }
            )

    header = {
        "dataset_id": parameters["dataset_id"],
        "schema_version": SCHEMA_VERSION,
        "sha256": compute_dataset_sha256(parse_rounds(rounds), parse_buy_records(buy_records)),
        "row_count": len(rounds),
        "synthetic": True,
        "created_at": parameters["created_at"],
        "source": (
            "SYNTHETIC data generated by scripts/generate_synthetic_fixture.py from "
            f"data/parameters.json synthetic_fixture (seed {parameters['seed']}). "
            "Not real match data."
        ),
    }
    document = {"header": header, "rounds": rounds, "buy_records": buy_records}
    parse_dataset_document(document)
    return document


def render(document: dict[str, Any]) -> str:
    """Serialize with one record per line, LF line endings, and a trailing newline."""

    def compact(value: Any) -> str:
        return json.dumps(value, separators=(",", ":"), ensure_ascii=False, allow_nan=False)

    lines = ["{", f'"header": {json.dumps(document["header"], indent=1, ensure_ascii=False)},']
    for section, trailer in (("rounds", ","), ("buy_records", "")):
        lines.append(f'"{section}": [')
        rows = [compact(row) for row in document[section]]
        lines.extend(row + "," for row in rows[:-1])
        lines.extend(rows[-1:])
        lines.append("]" + trailer)
    lines.append("}")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--parameters", type=Path, default=DEFAULT_PARAMETERS)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--check", action="store_true", help="compare with --out, do not write")
    args = parser.parse_args()

    text = render(build_document(load_generator_parameters(args.parameters)))
    if args.check:
        current = args.out.read_text(encoding="utf-8").replace("\r\n", "\n")
        if current != text:
            print(f"SYNTHETIC fixture {args.out} differs from the generator output.")
            return 1
        print(f"SYNTHETIC fixture {args.out} matches the generator output.")
        return 0
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    print(f"Wrote SYNTHETIC fixture {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
