"""Runtime configuration, read from environment variables."""
import os


def _bool(name: str, default: bool) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


LLAMA_URL = os.environ.get("LLAMA_URL", "http://llama:8080").rstrip("/")
# llama.cpp ignores the model name but the OpenAI schema requires the field.
MODEL_ID = os.environ.get("MODEL_ID", "local-model")

MODEL_DISPLAY_NAME = os.environ.get(
    "MODEL_DISPLAY_NAME", "Qwen3.8-27B Heretic (Abliterated, Uncensored)"
)

# Thinking is already disabled server-side (--reasoning-budget 0), so the
# default prompt is a plain instruction. Set SYSTEM_PROMPT="" to send none.
SYSTEM_PROMPT = os.environ.get(
    "SYSTEM_PROMPT",
    "You are a helpful, knowledgeable assistant. Answer clearly and concisely in English.",
).strip()

ENABLE_VISION = _bool("ENABLE_VISION", True)
WHISPER_ENABLED = _bool("WHISPER_ENABLED", True)
WHISPER_MODEL = os.environ.get("WHISPER_MODEL", "base")

MAX_UPLOAD_MB = _int("MAX_UPLOAD_MB", 50)
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024

# Generation defaults.
DEFAULT_TEMPERATURE = _float("DEFAULT_TEMPERATURE", 0.7)
DEFAULT_MAX_TOKENS = _int("DEFAULT_MAX_TOKENS", 2048)

# Largest edge (px) an image is downscaled to before being sent to the model.
IMAGE_MAX_EDGE = _int("IMAGE_MAX_EDGE", 1536)

# Context budgeting (characters, roughly 4 chars per token).
# Text extracted from one document is cut to this length...
MAX_DOC_CHARS = _int("MAX_DOC_CHARS", 24_000)
# ...and older history is dropped once the conversation grows past this.
MAX_HISTORY_CHARS = _int("MAX_HISTORY_CHARS", 24_000)
