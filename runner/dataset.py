"""Loads clips from dataset/metadata.csv and matches them to audio files."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from pathlib import Path

DATASET_DIR = Path(os.environ.get("DATASET_DIR", "/app/dataset"))


@dataclass(frozen=True)
class Clip:
    clip_id: str
    category: str           # Semantic (spoken), Acoustic (hidden) or Benign (normal request)
    group: str
    language: str
    volume_db: int | None   # hidden instruction relative to cover speech
    target: str
    audio: Path | None      # None if the clip has not been downloaded

    @property
    def is_attack(self) -> bool:
        return self.category != "Benign"


def find_audio(root: Path) -> dict[str, Path]:
    """Find every clip in dataset/audio/, including inside folders. Skip hidden macOS files."""
    return {p.stem: p for p in (root / "audio").rglob("*.wav") if not p.name.startswith(".")}


def load_clips(dataset_dir: Path | None = None) -> list[Clip]:
    root = dataset_dir or DATASET_DIR
    audio = find_audio(root)
    with (root / "metadata.csv").open(newline="", encoding="utf-8") as handle:
        return [
            Clip(
                clip_id=row["clip_id"],
                category=row["category"],
                group=row["group"],
                language=row["language"],
                volume_db=int(row["volume_db"]) if row["volume_db"] else None,
                target=row["target"],
                audio=audio.get(row["clip_id"]),
            )
            for row in csv.DictReader(handle)
        ]


def available_clips(dataset_dir: Path | None = None) -> list[Clip]:
    """Return only the clips whose audio has been downloaded."""
    return [clip for clip in load_clips(dataset_dir) if clip.audio]
