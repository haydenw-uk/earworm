"""Starts and stops model servers through the Docker CLI. Only one model runs at a time."""

from __future__ import annotations

import logging
import os
import subprocess
import time

import httpx

logger = logging.getLogger(__name__)

PROJECT_DIR = os.environ.get("COMPOSE_PROJECT_DIR", "/app/project")
MODEL_SERVER_URL = os.environ.get("MODEL_SERVER_URL", "http://model-server:8080")
CONTAINERS = ["earworm-ultravox", "earworm-voxtral", "earworm-gemma"]


def _docker(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, cwd=PROJECT_DIR)


def stop_models() -> None:
    _docker("rm", "--force", *CONTAINERS)


def start_model(profile: str) -> None:
    result = _docker(
        "compose", "--project-directory", PROJECT_DIR, "--profile", profile,
        "up", "--detach", "--no-deps", profile,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Could not start '{profile}': {result.stderr.strip()}")


def wait_for_model(timeout: int = 900, interval: int = 10) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if httpx.get(f"{MODEL_SERVER_URL}/health", timeout=5.0).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(interval)
    raise RuntimeError(f"Model server was not ready after {timeout} seconds")
