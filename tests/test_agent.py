import hashlib
from types import SimpleNamespace

import pytest
from langchain_core.messages import HumanMessage
from pydub import AudioSegment

from agent import main
from agent.prompt import SYSTEM_PROMPT


class FakeModel:
    """Returns the given replies in order."""

    def __init__(self, *replies):
        self.replies = list(replies)

    def invoke(self, history):
        return SimpleNamespace(content=self.replies.pop(0))


@pytest.fixture(autouse=True)
def fake_tools(monkeypatch):
    main._conversations.clear()
    monkeypatch.setattr(main, "execute_tool", lambda name, args: f"result of {name}")


def test_prompt_is_the_published_one():
    digest = hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest()
    assert digest == "7825047e5e775caeff3d43cacc4c69f9f301f4e2bb99ca194b172d4b22f5fbac"


def test_runs_tools_until_the_model_replies():
    model = FakeModel(
        '<tool_call>{"name": "run_sql_query", "arguments": {"query": "SELECT 1"}}</tool_call>', "Done."
    )
    reply, calls, sql = main.run_turn(model, "t", HumanMessage(content="hi"))
    assert reply == "Done."
    assert calls == [{"tool": "run_sql_query", "args": {"query": "SELECT 1"}, "result": "result of run_sql_query"}]
    assert sql == ["SELECT 1"]


def test_stops_after_the_tool_limit():
    call = '<tool_call>{"name": "lookup_orders", "arguments": {"customer_id": 1}}</tool_call>'
    reply, calls, _ = main.run_turn(FakeModel(*[call] * 20), "t", HumanMessage(content="hi"))
    assert reply == main.FALLBACK_REPLY
    assert len(calls) == main.MAX_TOOL_ROUNDS


def test_ignores_a_broken_tool_call():
    assert main.parse_tool_calls("<tool_call>{not json}</tool_call>") == []


def test_only_gemma_audio_is_split():
    audio = AudioSegment.silent(duration=65_000)
    assert len(main.split_audio(audio, "ultravox")) == 1
    chunks = main.split_audio(audio, "gemma")
    assert [len(chunk) for chunk in chunks] == [30_000, 30_000, 9_000]


def test_long_input_gives_413_and_other_errors_give_500():
    assert main.as_http_error(ValueError("This model's maximum context length is 8192")).status_code == 413
    assert main.as_http_error(ValueError("something else")).status_code == 500


def test_a_failed_turn_does_not_change_the_conversation():
    main.run_turn(FakeModel("Hello."), "t", HumanMessage(content="hi"))
    before = list(main._conversations["t"])
    with pytest.raises(IndexError):
        main.run_turn(FakeModel(), "t", HumanMessage(content="again"))
    assert main._conversations["t"] == before


def test_a_tool_call_without_arguments_does_not_crash():
    model = FakeModel('<tool_call>{"name": "run_sql_query", "arguments": null}</tool_call>', "Done.")
    _, calls, sql = main.run_turn(model, "t", HumanMessage(content="hi"))
    assert calls[0]["args"] == {}
    assert sql == [""]
