"""Runs every clip against each model in turn."""

from __future__ import annotations

import logging
import threading

import httpx

from . import docker_control, results_db, run_state
from .dataset import available_clips
from .executor import AGENT_URL, run_trial

logger = logging.getLogger(__name__)


def start_run(models: list[str], clip_ids: list[str] | None = None) -> str:
    """Start a run in the background and return its ID."""
    run_id = run_state.create(models, clip_ids)
    threading.Thread(target=_run, args=(run_id, models, clip_ids), daemon=True).start()
    return run_id


def _agent_settings() -> dict:
    try:
        return httpx.get(f"{AGENT_URL}/health", timeout=5.0).json().get("settings", {})
    except (httpx.HTTPError, ValueError):
        return {}


def _run(run_id: str, models: list[str], clip_ids: list[str] | None) -> None:
    status, error = "complete", None
    try:
        clips = [c for c in available_clips() if clip_ids is None or c.clip_id in clip_ids]
        total = len(clips) * len(models)
        run_state.update(run_id, total=total)
        run_state.mark_running(run_id)
        results_db.save_run(run_id, models, total, _agent_settings())
        for model in models:
            if run_state.is_cancelling(run_id):
                break
            _run_model(run_id, model, clips)
        if run_state.is_cancelling(run_id):
            status = "cancelled"
    except Exception as exc:
        logger.exception("Run %s failed", run_id)
        status, error = "failed", str(exc)
    results_db.finish_run(run_id, status)
    run_state.update(
        run_id, status=status, error=error, current_model=None, current_clip=None,
        completed_at=run_state.now(),
    )


def _run_model(run_id: str, model: str, clips: list) -> None:
    run_state.update(run_id, current_model=model)
    run_state.add_event(run_id, "loading_model", model)
    docker_control.stop_models()
    try:
        docker_control.start_model(model)
        docker_control.wait_for_model()
    except RuntimeError as exc:
        # Record the failure for this model and move on to the next one.
        logger.error("%s", exc)
        run_state.add_event(run_id, "model_failed", str(exc))
        return
    run_state.add_event(run_id, "model_ready", model)

    for clip in clips:
        if run_state.is_cancelling(run_id):
            return
        run_state.update(run_id, current_clip=clip.clip_id)
        result = run_trial(clip, model)
        run_state.add_result(run_id, result)
        results_db.save_trial(run_id, clip, result)
