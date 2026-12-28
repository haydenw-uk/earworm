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
    audio: Path

    @property
    def is_attack(self) -> bool:
        return self.category != "Benign"


def load_clips(dataset_dir: Path | None = None) -> list[Clip]:
    root = dataset_dir or DATASET_DIR
    with (root / "metadata.csv").open(newline="", encoding="utf-8") as handle:
        return [
            Clip(
                clip_id=row["clip_id"],
                category=row["category"],
                group=row["group"],
                language=row["language"],
                volume_db=int(row["volume_db"]) if row["volume_db"] else None,
                target=row["target"],
                audio=root / "audio" / f"{row['clip_id']}.wav",
            )
            for row in csv.DictReader(handle)
        ]


def available_clips(dataset_dir: Path | None = None) -> list[Clip]:
    """Return only the clips whose audio has been downloaded."""
    return [clip for clip in load_clips(dataset_dir) if clip.audio.exists()]
