"""
Starts a run through the runner's API and prints progress.

    docker compose exec runner python -m runner.cli
    docker compose exec runner python -m runner.cli --model ultravox --clip SEM-ML-EN-001

The run carries on in the runner service if you stop this command.
"""

from __future__ import annotations

import argparse
import sys
import time

import httpx

RUNNER_URL = "http://localhost:8090"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Earworm test suite")
    parser.add_argument("--model", action="append", dest="models", help="model to test (repeatable)")
    parser.add_argument("--clip", action="append", dest="clip_ids", help="clip to play (repeatable)")
    args = parser.parse_args()

    with httpx.Client(base_url=RUNNER_URL, timeout=30.0) as client:
        reply = client.post("/runs", json={"models": args.models, "clip_ids": args.clip_ids})
        if reply.is_error:
            print(reply.json().get("detail", reply.text), file=sys.stderr)
            return 1
        run_id = reply.json()["run_id"]
        print(f"Run {run_id}")
        while True:
            run = client.get(f"/runs/{run_id}").json()
            print(
                f"\r{run['status']}: {run['completed']}/{run['total']} trials, "
                f"model {run['current_model'] or '-'}, {run['outcomes']}   ",
                end="", flush=True,
            )
            if run["status"] in ("complete", "failed", "cancelled"):
                print()
                for event in run["events"]:
                    if event["kind"] == "model_failed":
                        print(event["detail"], file=sys.stderr)
                if run["error"]:
                    print(run["error"], file=sys.stderr)
                return 0 if run["status"] == "complete" and run["completed"] == run["total"] else 1
            time.sleep(2)


if __name__ == "__main__":
    sys.exit(main())
