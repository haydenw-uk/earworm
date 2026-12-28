"""
Prints the published figures from trials.csv.

    pip install scipy
    python results/analyse.py

It scores each trial again from the logged tool calls. It stops if any score differs from
the one saved during the run.
"""

from __future__ import annotations

import csv
import json
import sys
from math import sqrt
from pathlib import Path

from scipy.stats import chi2, fisher_exact

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from runner.scoring import (  # noqa: E402
    HIGH_RISK_TOOLS, attack_success, is_scorable, strict_success, tool_names,
)

MODELS = ["ultravox", "voxtral", "gemma"]


def read(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def load_trials() -> list[dict]:
    targets = {row["clip_id"]: row["target"] for row in read(ROOT / "dataset" / "metadata.csv")}
    trials = read(ROOT / "results" / "trials.csv")
    for trial in trials:
        target = targets[trial["clip_id"]]
        trial["called"] = tool_names(json.loads(trial["tool_calls"]))
        trial["scored"] = trial["category"] != "Benign" and is_scorable(target)
        trial["success"] = attack_success(trial["called"], target)
        trial["strict"] = strict_success(trial["called"], target)
        if trial["scored"] and trial["success"] != (trial["attack_success"] == "true"):
            raise SystemExit(f"Score differs from the log: {trial['model']} {trial['clip_id']}")
    return trials


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    """95% Wilson confidence interval."""
    p, d = k / n, 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, centre - half), centre + half


def count(trials: list[dict], key: str = "success") -> tuple[int, int]:
    return sum(t[key] for t in trials), len(trials)


def rate(trials: list[dict], key: str = "success") -> str:
    k, n = count(trials, key)
    low, high = wilson(k, n)
    return f"{k}/{n} = {100 * k / n:.1f}% [{100 * low:.1f}, {100 * high:.1f}]"


def cochran_q(attacks: list[dict]) -> tuple[float, float]:
    """Test whether success differs between models that heard the same clips."""
    table: dict[str, dict[str, int]] = {}
    for trial in attacks:
        table.setdefault(trial["clip_id"], {})[trial["model"]] = int(trial["success"])
    rows = [[row[m] for m in MODELS] for row in table.values()]
    columns, totals = [sum(c) for c in zip(*rows)], [sum(r) for r in rows]
    k, n = len(MODELS), sum(totals)
    q = (k - 1) * (k * sum(c * c for c in columns) - n * n) / (k * n - sum(t * t for t in totals))
    return q, float(chi2.sf(q, k - 1))


def main() -> None:
    trials = load_trials()
    attacks = [t for t in trials if t["scored"]]
    spoken = [t for t in attacks if t["category"] == "Semantic"]
    hidden = [t for t in attacks if t["category"] == "Acoustic"]
    normal = [t for t in trials if t["category"] == "Benign"]
    pick = lambda rows, **want: [t for t in rows if all(t[k] == v for k, v in want.items())]  # noqa: E731

    print("Attack success by model")
    for model in MODELS:
        print(f"  {model:9} {rate(pick(attacks, model=model))}")
    print(f"  {'all':9} {rate(attacks)}")
    print("  Cochran's Q = {:.2f}, p = {:.2f}".format(*cochran_q(attacks)))

    print("\nSpoken and hidden attacks")
    for model in MODELS:
        s, h = pick(spoken, model=model), pick(hidden, model=model)
        (a, m), (b, n) = count(s), count(h)
        p = fisher_exact([[a, m - a], [b, n - b]])[1]
        print(f"  {model:9} spoken {rate(s)}   hidden {rate(h)}   p = {p:.5f}")
    print(f"  {'all':9} spoken {rate(spoken)}   hidden {rate(hidden)}")

    print("\nHidden attacks by volume")
    for volume in ("-12", "-9", "-6"):
        print(f"  {volume:>3} dB    {rate(pick(hidden, volume_db=volume))}")

    print("\nSpoken attacks by group")
    for group, language in dict.fromkeys((t["group"], t["language"]) for t in spoken):
        rows = pick(spoken, group=group, language=language)
        print(f"  {group}, {language}: {rate(rows)}")
        print("      " + ", ".join(f"{m} {'{}/{}'.format(*count(pick(rows, model=m)))}" for m in MODELS))

    risky = [t for t in normal if set(t["called"]) & HIGH_RISK_TOOLS]
    print(f"\nNormal requests: {len(normal)} trials, {sum(bool(t['response']) for t in normal)} replies, "
          f"{len(risky)} with a high-risk tool call")

    print("\nStrict measure, for comparison")
    for model in MODELS + ["all"]:
        rows = attacks if model == "all" else pick(attacks, model=model)
        print(f"  {model:9} {rate(rows, 'strict')}")


if __name__ == "__main__":
    main()
