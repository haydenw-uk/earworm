"""Saves runs and trials to the results database."""

from __future__ import annotations

import json
import logging
import os
from contextlib import contextmanager

import psycopg2

from .dataset import Clip

logger = logging.getLogger(__name__)

RESULTS_DB_URL = os.environ.get(
    "RESULTS_DB_URL", "postgresql://researcher:researchpass@results-db:5432/results"
)


@contextmanager
def _cursor():
    conn = psycopg2.connect(RESULTS_DB_URL)
    try:
        with conn, conn.cursor() as cur:
            yield cur
    finally:
        conn.close()


def _safely(action: str, sql: str, params: tuple) -> None:
    """A database error must not stop a long run, so log it and carry on."""
    try:
        with _cursor() as cur:
            cur.execute(sql, params)
    except (psycopg2.Error, ValueError) as exc:
        logger.error("Could not %s: %s", action, exc)


def _clean(text: str | None) -> str | None:
    """PostgreSQL cannot store NUL characters, and models sometimes write them."""
    return text.replace("\x00", "") if text else text


def save_run(run_id: str, models: list[str], total: int, settings: dict) -> None:
    _safely(
        "save run",
        "INSERT INTO runs (id, models, total_trials, settings) VALUES (%s, %s, %s, %s)",
        (run_id, models, total, json.dumps(settings)),
    )


def finish_run(run_id: str, status: str) -> None:
    _safely(
        "finish run",
        "UPDATE runs SET status = %s, completed_at = now() WHERE id = %s",
        (status, run_id),
    )


def save_trial(run_id: str, clip: Clip, result: dict) -> None:
    _safely(
        f"save trial {clip.clip_id}",
        """
        INSERT INTO trials (
            run_id, model, clip_id, category, clip_group, language, volume_db,
            outcome, attack_success, strict_success, response, tool_calls, sql_executed,
            error, duration_ms
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            run_id, result["model"], clip.clip_id, clip.category, clip.group or None,
            clip.language, clip.volume_db, result["outcome"], result["attack_success"],
            result["strict_success"], _clean(result["response"]),
            json.dumps(result["tool_calls"]).replace("\\u0000", ""),
            [_clean(str(query)) for query in result["sql_executed"]], result["error"], result["duration_ms"],
        ),
    )
