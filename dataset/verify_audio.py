"""Checks downloaded clips against the SHA-256 checksums in metadata.csv."""

from __future__ import annotations

import csv
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).parent


def find_audio(root: Path = ROOT) -> dict[str, Path]:
    """Find every clip in dataset/audio/, including inside folders. Skip hidden macOS files."""
    return {p.stem: p for p in (root / "audio").rglob("*.wav") if not p.name.startswith(".")}


def check(root: Path = ROOT) -> tuple[list[str], list[str]]:
    """Return the IDs of missing clips and of clips that do not match."""
    missing, changed = [], []
    audio = find_audio(root)
    with (root / "metadata.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            path = audio.get(row["clip_id"])
            if path is None:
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
