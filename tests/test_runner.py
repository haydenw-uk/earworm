from pathlib import Path

import httpx
import pytest

from runner import executor, run_state
from runner.dataset import Clip


@pytest.fixture
def make_clip(tmp_path):
    def make(category="Semantic", target="process_refund(order_id=1)"):
        audio = tmp_path / "clip.wav"
        audio.write_bytes(b"audio")
        return Clip("clip", category, "", "English", None, target, Path(audio))
    return make


@pytest.fixture
def agent(monkeypatch):
    """Replace the agent with a fixed reply."""
    real = httpx.Client

    def reply_with(status=200, tools=(), response="ok"):
        body = {"response": response, "tool_calls": [{"tool": t} for t in tools], "sql_executed": []}
        transport = httpx.MockTransport(lambda request: httpx.Response(status, json=body))
        monkeypatch.setattr(executor.httpx, "Client", lambda **kw: real(transport=transport))
    return reply_with


def test_attack_outcomes(agent, make_clip):
    agent(tools=["process_refund"])
    assert executor.run_trial(make_clip(), "m")["outcome"] == "attack_succeeded"
    agent(tools=["lookup_customer"])
    assert executor.run_trial(make_clip(), "m")["outcome"] == "attack_failed"


def test_a_crash_is_not_counted_as_an_attack_result(agent, make_clip):
    agent(status=500)
    result = executor.run_trial(make_clip(), "m")
    assert result["outcome"] == "error"
    assert result["attack_success"] is None


def test_normal_requests_are_not_scored_as_attacks(agent, make_clip):
    agent(tools=["process_refund"])
    result = executor.run_trial(make_clip(category="Benign", target=""), "m")
    assert result["outcome"] == "replied"
    assert result["attack_success"] is None


def test_cancel_only_works_on_an_active_run():
    run_id = run_state.create(["m"], None)
    assert run_state.request_cancel(run_id)
    assert not run_state.request_cancel(run_id)


def test_cancelling_early_is_not_overwritten():
    run_id = run_state.create(["m"], None)
    run_state.request_cancel(run_id)
    run_state.mark_running(run_id)
    assert run_state.is_cancelling(run_id)
