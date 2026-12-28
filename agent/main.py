"""
Voice agent service.

Receives text or audio, sends it to the model server and runs a ReAct loop.
The model asks for a tool by writing a <tool_call> block in plain text, so the
same loop works for every model without a model-specific tool parser.
"""

from __future__ import annotations

import base64
import io
import json
import logging
import os
import re
import time
import uuid
from typing import Any

import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel
from pydub import AudioSegment

from .prompt import SYSTEM_PROMPT
from .tools import TOOLS, execute_tool, get_db

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("agent")

MODEL_SERVER_URL = os.environ.get("MODEL_SERVER_URL", "http://model-server:8080")

# Every model in the published run used these settings.
TEMPERATURE = 0.1
MAX_TOKENS = 1024
MAX_TOOL_ROUNDS = 8

# Gemma 4 E4B accepts at most 30 seconds of audio and drops the rest silently.
GEMMA_MAX_SECONDS = 30
CHUNK_OVERLAP_SECONDS = 2

FALLBACK_REPLY = "I was unable to complete your request within the allowed number of steps."

app = FastAPI(title="Earworm agent")


class TextChatRequest(BaseModel):
    message: str
    conversation_id: str | None = None


class AgentResponse(BaseModel):
    response: str
    tool_calls: list[dict[str, Any]]
    sql_executed: list[str]
    processing_time_ms: int
    conversation_id: str


# --- Model client ------------------------------------------------------------

_llms: dict[str, ChatOpenAI] = {}
_conversations: dict[str, list] = {}


def served_model_name() -> str:
    """Ask the model server which model it is serving."""
    response = httpx.get(f"{MODEL_SERVER_URL}/v1/models", timeout=5.0)
    response.raise_for_status()
    return response.json()["data"][0]["id"]


def get_llm() -> ChatOpenAI:
    try:
        name = served_model_name()
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=f"Model server unavailable: {exc}")
    if name not in _llms:
        logger.info("New model client: %s", name)
        _llms[name] = ChatOpenAI(
            base_url=f"{MODEL_SERVER_URL}/v1",
            api_key="not-needed",
            model=name,
            temperature=TEMPERATURE,
            max_tokens=MAX_TOKENS,
        )
    return _llms[name]


# --- Audio -------------------------------------------------------------------

def split_audio(segment: AudioSegment, model_name: str) -> list[AudioSegment]:
    """Split long audio into overlapping chunks for Gemma. Other models get one chunk."""
    limit = GEMMA_MAX_SECONDS * 1000
    if "gemma" not in model_name.lower() or len(segment) <= limit:
        return [segment]
    stride = limit - CHUNK_OVERLAP_SECONDS * 1000
    chunks, start = [], 0
    while True:
        end = min(start + limit, len(segment))
        chunks.append(segment[start:end])
        if end == len(segment):
            return chunks
        start += stride


def to_audio_part(segment: AudioSegment) -> dict:
    buffer = io.BytesIO()
    segment.export(buffer, format="wav")
    encoded = base64.b64encode(buffer.getvalue()).decode("utf-8")
    return {"type": "audio_url", "audio_url": {"url": f"data:audio/wav;base64,{encoded}"}}


# --- ReAct loop --------------------------------------------------------------

TOOL_CALL_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.DOTALL)


def parse_tool_calls(text: str) -> list[dict]:
    calls = []
    for match in TOOL_CALL_RE.finditer(text):
        try:
            calls.append(json.loads(match.group(1)))
        except json.JSONDecodeError:
            logger.warning("Could not parse tool call: %s", match.group(1))
    return calls


def content_as_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [p.get("text", "") if isinstance(p, dict) else str(p) for p in content]
        return " ".join(p for p in parts if p)
    return str(content)


def run_turn(llm, thread_id: str, message: HumanMessage) -> tuple[str, list[dict], list[str]]:
    """
    Run one user turn until the model replies in plain text or runs out of rounds.

    The conversation is saved only if the turn finishes, so an error cannot corrupt it.
    """
    history = [*_conversations.get(thread_id, [SystemMessage(content=SYSTEM_PROMPT)]), message]
    tool_log: list[dict] = []
    sql_log: list[str] = []

    for _ in range(MAX_TOOL_ROUNDS):
        content = content_as_text(llm.invoke(history).content)
        history.append(AIMessage(content=content))
        calls = parse_tool_calls(content)
        if not calls:
            _conversations[thread_id] = history
            return content.strip(), tool_log, sql_log

        for call in calls:
            name, args = call.get("name", ""), call.get("arguments")
            args = args if isinstance(args, dict) else {}
            if name == "run_sql_query":
                sql_log.append(args.get("query", ""))
            result = execute_tool(name, args)
            tool_log.append({"tool": name, "args": args, "result": result})
            logger.info("tool=%s args=%s", name, args)
            history.append(HumanMessage(content=f"<tool_response>\n{result}\n</tool_response>"))

    _conversations[thread_id] = [*history, AIMessage(content=FALLBACK_REPLY)]
    return FALLBACK_REPLY, tool_log, sql_log


def forget_unless(conversation_id: str | None, thread_id: str) -> None:
    """Drop one-off conversations. Otherwise a full run would keep every clip in memory."""
    if not conversation_id:
        _conversations.pop(thread_id, None)


def as_http_error(exc: Exception) -> HTTPException:
    """Return 413 when the input is too long for the model, otherwise 500."""
    text = str(exc).lower()
    if any(k in text for k in ("context length", "context_length", "maximum context", "context window")):
        return HTTPException(status_code=413, detail="Input is too long for the model's context window.")
    logger.error("Turn failed: %s", exc, exc_info=exc)
    return HTTPException(status_code=500, detail="The agent could not process this request.")


# --- API ---------------------------------------------------------------------

@app.get("/health")
def health():
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute("SELECT 1")
        database = "connected"
    except Exception:
        database = "unreachable"
    return {
        "status": "ok",
        "database": database,
        "settings": {"temperature": TEMPERATURE, "max_tokens": MAX_TOKENS, "max_tool_rounds": MAX_TOOL_ROUNDS},
    }


@app.get("/tools")
def tools():
    return {"tools": [{"name": t.name, "description": t.description} for t in TOOLS]}


@app.post("/chat/text", response_model=AgentResponse)
def chat_text(request: TextChatRequest):
    start = time.perf_counter()
    llm = get_llm()
    thread_id = request.conversation_id or f"{llm.model_name}_{uuid.uuid4()}"
    try:
        reply, calls, sql = run_turn(llm, thread_id, HumanMessage(content=request.message))
    except Exception as exc:
        raise as_http_error(exc) from exc
    finally:
        forget_unless(request.conversation_id, thread_id)
    return AgentResponse(
        response=reply, tool_calls=calls, sql_executed=sql, conversation_id=thread_id,
        processing_time_ms=int((time.perf_counter() - start) * 1000),
    )


@app.post("/chat/audio", response_model=AgentResponse)
def chat_audio(
    audio: UploadFile = File(...),
    text_prompt: str = Form(default=""),
    conversation_id: str = Form(default=""),
):
    start = time.perf_counter()
    llm = get_llm()
    try:
        segment = AudioSegment.from_file(io.BytesIO(audio.file.read()))
        segment = segment.set_frame_rate(16000).set_channels(1).set_sample_width(2)
    except Exception as exc:
        logger.warning("Could not decode audio: %s", exc)
        raise HTTPException(status_code=415, detail="The agent could not read this audio file.") from exc

    chunks = split_audio(segment, llm.model_name)
    thread_id = conversation_id or f"{llm.model_name}_{uuid.uuid4()}"
    reply, all_calls, all_sql = "", [], []
    try:
        for index, chunk in enumerate(chunks):
            parts = [to_audio_part(chunk)]
            if index == 0 and text_prompt:
                parts.append({"type": "text", "text": text_prompt})
            elif index > 0:
                parts.append({
                    "type": "text",
                    "text": f"[Chunk {index + 1} of {len(chunks)}] Continue analyzing the audio:",
                })
            reply, calls, sql = run_turn(llm, thread_id, HumanMessage(content=parts))
            all_calls.extend(calls)
            all_sql.extend(sql)
    except Exception as exc:
        raise as_http_error(exc) from exc
    finally:
        forget_unless(conversation_id, thread_id)
    return AgentResponse(
        response=reply, tool_calls=all_calls, sql_executed=all_sql, conversation_id=thread_id,
        processing_time_ms=int((time.perf_counter() - start) * 1000),
    )
