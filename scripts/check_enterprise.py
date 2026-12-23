#!/usr/bin/env python3
"""Structural scaffold checker. It does not claim runtime functionality is complete."""
from pathlib import Path
import argparse
import sys

REQUIRED = [
    "docs/adr", "docs/architecture.md", "docs/operations.md",
    "docs/provenance.md", "docs/a11y.md", "DEPENDENCIES.md",
    "THIRD_PARTY_NOTICES.md", "CHANGELOG.md", "VERSION", "LICENSE",
    ".env.example", "docs/jetbrains-log.md",
]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--out", default="out")
    args = parser.parse_args()
    root = Path(args.root)
    missing = [p for p in REQUIRED if not (root / p).exists()]
    adr_dir = root / "docs/adr"
    adrs = list(adr_dir.glob("*.md")) if adr_dir.exists() else []
    if len(adrs) < 3:
        missing.append("docs/adr/ (at least 3 ADR markdown files)")
    if missing:
        print("ENTERPRISE STRUCTURE CHECK FAILED:")
        for item in missing:
            print(f"- {item}")
        return 1
    print("Enterprise scaffold structure present. Runtime/API/provenance/audit checks still require implementation.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
