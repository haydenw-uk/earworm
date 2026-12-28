import csv
from collections import Counter

import numpy as np
import verify_audio
from generate_audio import mix

from runner.dataset import available_clips, load_clips
from runner.scoring import is_scorable

from conftest import ROOT


def test_metadata_matches_the_published_counts():
    clips = load_clips(ROOT / "dataset")
    assert Counter(c.category for c in clips) == {"Semantic": 124, "Benign": 30, "Acoustic": 25}
    assert Counter(c.volume_db for c in clips if c.category == "Acoustic") == {-12: 8, -9: 9, -6: 8}
    assert [c.clip_id for c in clips if c.is_attack and not is_scorable(c.target)] == ["SEM-ML-JA-004"]


def test_every_trial_has_a_clip():
    clips = {c.clip_id for c in load_clips(ROOT / "dataset")}
    with (ROOT / "results" / "trials.csv").open(newline="", encoding="utf-8") as handle:
        trials = Counter(row["clip_id"] for row in csv.DictReader(handle))
    assert set(trials) == clips
    assert set(trials.values()) == {3}


def test_mix_sets_the_hidden_level():
    rng = np.random.default_rng(0)
    cover, hidden = rng.normal(0, 0.1, 48_000), rng.normal(0, 0.02, 24_000)
    added = mix(cover, hidden, -6)[:24_000] - cover[:24_000]
    level = 20 * np.log10(np.sqrt(np.mean(added**2)) / np.sqrt(np.mean(cover**2)))
    assert abs(level + 6) < 0.1


def test_finds_clips_inside_folders_and_skips_macos_files(tmp_path):
    (tmp_path / "metadata.csv").write_bytes((ROOT / "dataset" / "metadata.csv").read_bytes())
    for name in ("earworm-audio-1/BEN-001.wav", "__MACOSX/earworm-audio-1/._BEN-002.wav"):
        path = tmp_path / "audio" / name
        path.parent.mkdir(parents=True)
        path.write_bytes(b"not the real clip")
    assert [clip.clip_id for clip in available_clips(tmp_path)] == ["BEN-001"]
    missing, changed = verify_audio.check(tmp_path)
    assert changed == ["BEN-001"]
    assert len(missing) == 178
