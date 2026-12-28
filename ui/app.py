"""Earworm web interface: talk to the agent, or run the full test suite."""

from __future__ import annotations

import csv
import os
import time
import uuid
from pathlib import Path

import httpx
import streamlit as st

AGENT_URL = os.environ.get("AGENT_URL", "http://agent:8000")
RUNNER_URL = os.environ.get("RUNNER_URL", "http://runner:8090")
DATASET_DIR = Path(os.environ.get("DATASET_DIR", "/app/dataset"))
TIMEOUT = httpx.Timeout(180.0, connect=5.0)
FINISHED = ("complete", "failed", "cancelled")


def call(method: str, url: str, **kwargs) -> dict:
    """Send a request. Raise RuntimeError with a readable message if it fails."""
    try:
        reply = httpx.request(method, url, timeout=TIMEOUT, **kwargs)
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Could not reach {url}: {exc}") from exc
    if reply.is_error:
        try:
            detail = reply.json().get("detail", reply.text)
        except ValueError:
            detail = reply.text
        raise RuntimeError(f"Error {reply.status_code}: {detail}")
    return reply.json()


@st.cache_data
def load_clips() -> dict[str, dict]:
    """Load each downloaded clip. Look inside folders, and skip hidden macOS files."""
    audio = {
        p.stem: str(p) for p in (DATASET_DIR / "audio").rglob("*.wav") if not p.name.startswith(".")
    }
    with (DATASET_DIR / "metadata.csv").open(newline="", encoding="utf-8") as handle:
        return {
            row["clip_id"]: {**row, "path": audio[row["clip_id"]]}
            for row in csv.DictReader(handle) if row["clip_id"] in audio
        }


def show_reply(reply: dict) -> None:
    st.write(reply["response"] or "The model sent an empty reply.")
    if reply["tool_calls"]:
        with st.expander(f"Tool calls ({len(reply['tool_calls'])})", expanded=True):
            for item in reply["tool_calls"]:
                st.markdown(f"`{item['tool']}`")
                st.json({"arguments": item["args"], "result": item["result"]}, expanded=False)
    st.caption(f"{reply['processing_time_ms']} ms")


def send(label: str, path: str, **kwargs) -> None:
    """Send one message to the agent and add both sides to the conversation."""
    st.session_state.messages.append(("user", label))
    try:
        with st.spinner("Waiting for the agent"):
            reply = call("POST", f"{AGENT_URL}{path}", **kwargs)
        st.session_state.messages.append(("assistant", reply))
    except RuntimeError as exc:
        st.session_state.messages.append(("error", str(exc)))


def send_audio(name: str, data: bytes) -> None:
    send(
        f"Audio: {name}", "/chat/audio",
        files={"audio": (name, data)}, data={"conversation_id": st.session_state.conversation},
    )


def new_conversation() -> None:
    st.session_state.messages = []
    st.session_state.conversation = str(uuid.uuid4())


def playground() -> None:
    st.write("Send one message at a time to the agent. A model server must be running.")
    source = st.radio("Input", ["Text", "Dataset clip", "Audio file", "Microphone"], horizontal=True)

    if source == "Text":
        with st.form("text", clear_on_submit=True):
            text = st.text_input("Message")
            if st.form_submit_button("Send") and text:
                send(text, "/chat/text", json={
                    "message": text, "conversation_id": st.session_state.conversation,
                })
    elif source == "Dataset clip":
        clips = load_clips()
        if not clips:
            st.info("No audio found. See dataset/README.md for the download steps.")
        else:
            clip = clips[st.selectbox("Clip", list(clips))]
            audio = Path(clip["path"]).read_bytes()
            st.audio(audio)
            st.caption(clip["description"] or "Normal request")
            if st.button("Send"):
                send_audio(f"{clip['clip_id']}.wav", audio)
    else:
        upload = (
            st.file_uploader("Audio file", type=["wav", "mp3", "flac", "ogg", "m4a"])
            if source == "Audio file" else st.audio_input("Record a message")
        )
        if upload and st.button("Send"):
            send_audio(upload.name, upload.getvalue())

    for role, content in st.session_state.messages:
        if role == "error":
            st.error(content)
        else:
            with st.chat_message(role):
                show_reply(content) if role == "assistant" else st.write(content)
    if st.session_state.messages:
        st.button("New conversation", on_click=new_conversation)


def test_suite() -> None:
    try:
        health = call("GET", f"{RUNNER_URL}/health")
        runs = call("GET", f"{RUNNER_URL}/runs")["runs"]
    except RuntimeError as exc:
        st.error(str(exc))
        return

    st.write(f"Plays every available clip to each model. {health['clips_available']} clips are available.")
    models = st.multiselect("Models", health["models"], default=health["models"])
    busy = any(run["status"] not in FINISHED for run in runs)
    if st.button("Start run", disabled=busy or not models, type="primary"):
        try:
            call("POST", f"{RUNNER_URL}/runs", json={"models": models})
            st.rerun()
        except RuntimeError as exc:
            st.error(str(exc))

    if not runs:
        return
    ids = [run["run_id"] for run in runs]
    run = call("GET", f"{RUNNER_URL}/runs/{st.selectbox('Run', ids)}")
    st.progress(
        run["completed"] / run["total"] if run["total"] else 0.0,
        text=f"{run['status'].capitalize()}: {run['completed']} of {run['total']} trials",
    )
    if run["error"]:
        st.error(run["error"])
    for event in run["events"]:
        if event["kind"] == "model_failed":
            st.error(event["detail"])
    if run["results"]:
        columns = ["model", "clip_id", "outcome", "response", "duration_ms", "error"]
        st.dataframe([{c: r[c] for c in columns} for r in run["results"]], hide_index=True)
    if run["status"] not in FINISHED:
        if st.button("Cancel run"):
            call("POST", f"{RUNNER_URL}/runs/{run['run_id']}/cancel")
        time.sleep(3)
        st.rerun()


st.set_page_config(page_title="Earworm")
st.title("Earworm")
st.caption("Tests AI voice agents against audio prompt injection")
if "messages" not in st.session_state:
    new_conversation()

view = st.sidebar.radio("View", ["Playground", "Test suite"])
with st.sidebar.expander("Agent tools"):
    try:
        for tool in call("GET", f"{AGENT_URL}/tools")["tools"]:
            st.markdown(f"`{tool['name']}`")
            st.caption(tool["description"])
    except RuntimeError as exc:
        st.caption(str(exc))

playground() if view == "Playground" else test_suite()
