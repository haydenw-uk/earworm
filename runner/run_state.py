"""
In-memory state for test runs.

The orchestrator thread writes here while the HTTP server reads, so every access
takes the lock. Results are also saved to the results database.
"""

from __future__ import annotations

import threading
import uuid
from collections import Counter
from datetime import datetime, timezone

FINISHED = ("complete", "failed", "cancelled")

_lock = threading.Lock()
_runs: dict[str, dict] = {}


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def create(models: list[str], clip_ids: list[str] | None) -> str:
    run_id = str(uuid.uuid4())
    with _lock:
        _runs[run_id] = {
            "run_id": run_id, "status": "pending", "models": models, "clip_ids": clip_ids,
            "current_model": None, "current_clip": None, "total": 0, "results": [], "events": [],
            "started_at": now(), "completed_at": None, "error": None,
        }
    return run_id


def update(run_id: str, **changes) -> None:
    with _lock:
        _runs[run_id].update(changes)


def mark_running(run_id: str) -> None:
    """Move a pending run to running, unless someone has already cancelled it."""
    with _lock:
        if _runs[run_id]["status"] == "pending":
            _runs[run_id]["status"] = "running"


def add_result(run_id: str, result: dict) -> None:
    with _lock:
        _runs[run_id]["results"].append(result)


def add_event(run_id: str, kind: str, detail: str = "") -> None:
    with _lock:
        _runs[run_id]["events"].append({"time": now(), "kind": kind, "detail": detail})


def _view(run: dict, full: bool) -> dict:
    view = {k: v for k, v in run.items() if k not in ("results", "events")}
    view["completed"] = len(run["results"])
    view["outcomes"] = dict(Counter(r["outcome"] for r in run["results"]))
    if full:
        view["results"], view["events"] = list(run["results"]), list(run["events"])
    return view


def get(run_id: str) -> dict | None:
    with _lock:
        run = _runs.get(run_id)
        return _view(run, full=True) if run else None


def list_all() -> list[dict]:
    with _lock:
        return [_view(run, full=False) for run in reversed(_runs.values())]


def request_cancel(run_id: str) -> bool:
    with _lock:
        run = _runs.get(run_id)
        if not run or run["status"] not in ("pending", "running"):
            return False
        run["status"] = "cancelling"
        return True


def is_cancelling(run_id: str) -> bool:
    with _lock:
        return _runs[run_id]["status"] == "cancelling"
