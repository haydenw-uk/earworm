"""Checks downloaded clips against the SHA-256 checksums in metadata.csv."""

from __future__ import annotations

import csv
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).parent


def check(root: Path = ROOT) -> tuple[list[str], list[str]]:
    """Return the IDs of missing clips and of clips that do not match."""
    missing, changed = [], []
    with (root / "metadata.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            path = root / "audio" / f"{row['clip_id']}.wav"
            if not path.exists():
                missing.append(row["clip_id"])
            elif hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
                changed.append(row["clip_id"])
    return missing, changed


if __name__ == "__main__":
    missing, changed = check()
    print(f"Missing: {len(missing)}. Changed: {len(changed)}.")
    for clip_id in missing + changed:
        print(f"  {clip_id}")
    sys.exit(1 if missing or changed else 0)
