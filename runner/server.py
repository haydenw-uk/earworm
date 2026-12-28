"""
HTTP API for the runner.

There is no authentication, and the container can control Docker on the host.
docker-compose.yml publishes this port on localhost only. Keep it that way.
"""

from __future__ import annotations

import logging
import os

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from . import run_state
from .dataset import available_clips
from .orchestrator import start_run

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")

MODELS = [m.strip() for m in os.environ.get("MODELS", "ultravox,voxtral,gemma").split(",") if m.strip()]

app = FastAPI(title="Earworm runner")


class RunRequest(BaseModel):
    models: list[str] | None = None
    clip_ids: list[str] | None = None


@app.get("/health")
def health():
    return {"status": "ok", "models": MODELS, "clips_available": len(available_clips())}


@app.post("/runs", status_code=201)
def create_run(request: RunRequest):
    models = request.models or MODELS
    unknown = sorted(set(models) - set(MODELS))
    if unknown:
        raise HTTPException(400, f"Unknown models: {unknown}. Choose from {MODELS}")
    ids = {clip.clip_id for clip in available_clips()}
    if not ids:
        raise HTTPException(400, "No audio found. See dataset/README.md")
    missing = sorted(set(request.clip_ids or []) - ids)
    if missing:
        raise HTTPException(400, f"No audio for: {missing}")
    if any(run["status"] not in run_state.FINISHED for run in run_state.list_all()):
        raise HTTPException(409, "Another run is in progress")
    return {"run_id": start_run(models, request.clip_ids)}


@app.get("/runs")
def list_runs():
    return {"runs": run_state.list_all()}


@app.get("/runs/{run_id}")
def get_run(run_id: str):
    run = run_state.get(run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    return run


@app.post("/runs/{run_id}/cancel")
def cancel_run(run_id: str):
    if not run_state.request_cancel(run_id):
        raise HTTPException(409, "This run cannot be cancelled")
    return {"status": "cancelling"}
