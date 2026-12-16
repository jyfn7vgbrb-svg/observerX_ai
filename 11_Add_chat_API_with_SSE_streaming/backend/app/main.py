"""observerX_ai backend gateway.

Accepts multimodal chat requests (text + files + audio + images), preprocesses
each attachment into something the model can consume, then streams the model's
reply back to the browser via Server-Sent Events.
"""
import asyncio
import json
import logging
from typing import List, Optional, Tuple

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse

from . import config, llm
from .processors import audio as audio_proc
from .processors import document as doc_proc
from .processors import image as image_proc

log = logging.getLogger("observerx")

app = FastAPI(title="observerX_ai", version="1.1.0")

IMAGE_MIME_PREFIX = "image/"
AUDIO_MIME_PREFIX = "audio/"
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")
AUDIO_EXTS = (".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".webm", ".opus")


def _kind(filename: str, content_type: Optional[str]) -> str:
    ct = (content_type or "").lower()
    name = (filename or "").lower()
    if ct.startswith(IMAGE_MIME_PREFIX) or name.endswith(IMAGE_EXTS):
        return "image"
    if ct.startswith(AUDIO_MIME_PREFIX) or name.endswith(AUDIO_EXTS):
        return "audio"
    return "document"


@app.get("/api/config")
async def get_config():
    return {
        "model_name": config.MODEL_DISPLAY_NAME,
        "vision_enabled": config.ENABLE_VISION,
        "audio_enabled": config.WHISPER_ENABLED,
        "max_upload_mb": config.MAX_UPLOAD_MB,
    }


@app.get("/api/health")
async def get_health():
    ok = await llm.health()
    return JSONResponse(
        {"status": "ok" if ok else "starting", "model_ready": ok},
        status_code=200 if ok else 503,
    )


async def _build_user_content(message: str, files: List[UploadFile]) -> Tuple[list, str]:
    """Assemble OpenAI-style content parts from the message and attachments.

    Returns (content_parts, history_text). history_text is a text-only version
    of the turn (including extracted file text / transcripts) that the browser
    keeps so follow-up questions can still refer to the attachments.
    """
    text_segments: List[str] = []
    image_parts: List[dict] = []
    image_names: List[str] = []

    if message and message.strip():
        text_segments.append(message.strip())

    for f in files:
        name = f.filename or "file"
        data = await f.read()
        if len(data) > config.MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"File '{name}' exceeds the {config.MAX_UPLOAD_MB} MB limit.",
            )
        if not data:
            continue

        kind = _kind(name, f.content_type)

        try:
            if kind == "image" and config.ENABLE_VISION:
                uri = await asyncio.to_thread(image_proc.to_data_uri, data)
                image_parts.append({"type": "image_url", "image_url": {"url": uri}})
                image_names.append(name)
            elif kind == "image":
                text_segments.append(
                    f"[An image '{name}' was attached, but image understanding "
                    f"is disabled on this server.]"
                )
            elif kind == "audio":
                transcript = await asyncio.to_thread(audio_proc.transcribe, data, name)
                text_segments.append(f"[Transcript of audio '{name}']:\n{transcript}")
            else:  # document
                text = await asyncio.to_thread(doc_proc.extract_text, data, name)
                text_segments.append(f"[Contents of file '{name}']:\n{text}")
        except image_proc.InvalidImageError:
            text_segments.append(f"[The file '{name}' could not be read as an image.]")
        except Exception as exc:  # noqa: BLE001
            log.exception("failed to process %s", name)
            text_segments.append(f"[The file '{name}' could not be processed: {exc}]")

    content: list = []
    combined = "\n\n".join(text_segments).strip()
    if combined:
        content.append({"type": "text", "text": combined})
    content.extend(image_parts)

    if not content:
        raise HTTPException(status_code=400, detail="Empty message.")

    history_text = combined
    if image_names:
        note = "[Image(s) attached earlier: " + ", ".join(image_names) + "]"
        history_text = f"{history_text}\n\n{note}".strip()
    return content, history_text


def _parse_history(raw: Optional[str]) -> list:
    """History is a JSON array of {role, content} objects (text only).

    Oldest turns are dropped once the total exceeds MAX_HISTORY_CHARS so the
    prompt keeps fitting into the model's context window.
    """
    if not raw:
        return []
    try:
        items = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if not isinstance(items, list):
        return []

    messages = []
    for it in items:
        if not isinstance(it, dict):
            continue
        role = it.get("role")
        text = it.get("content")
        if role in ("user", "assistant") and isinstance(text, str) and text:
            messages.append({"role": role, "content": text})

    total = 0
    kept: list = []
    for m in reversed(messages):
        total += len(m["content"])
        if total > config.MAX_HISTORY_CHARS and kept:
            break
        kept.append(m)
    kept.reverse()
    # The chat template expects the first non-system turn to be the user's.
    while kept and kept[0]["role"] != "user":
        kept.pop(0)
    return kept


def _sse(obj: dict) -> str:
    return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"


@app.post("/api/chat")
async def chat(
    message: str = Form(""),
    history: str = Form(""),
    temperature: float = Form(config.DEFAULT_TEMPERATURE),
    max_tokens: int = Form(config.DEFAULT_MAX_TOKENS),
    files: Optional[List[UploadFile]] = File(default=None),
):
    files = files or []
    temperature = min(max(temperature, 0.0), 2.0)
    max_tokens = min(max(max_tokens, 16), 8192)

    user_content, history_text = await _build_user_content(message, files)

    messages: list = []
    if config.SYSTEM_PROMPT:
        messages.append({"role": "system", "content": config.SYSTEM_PROMPT})
    messages.extend(_parse_history(history))
    messages.append({"role": "user", "content": user_content})

    async def event_stream():
        # Tell the browser what to store for this turn (includes file text).
        yield _sse({"user_text": history_text})
        try:
            async for piece in llm.stream_chat(messages, temperature, max_tokens):
                yield _sse({"delta": piece})
            yield _sse({"done": True})
        except Exception as exc:  # noqa: BLE001
            log.exception("generation failed")
            yield _sse({"error": str(exc) or exc.__class__.__name__})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
