"""Runtime configuration for the NLLB translation service.

Everything that used to be hard-coded in main.py (model id, device, request
limits) is read from environment variables here, so the same code can run
online, fully offline, or on another machine without edits.

Read order: process env > .env file (loaded by scripts/run.ps1) > defaults.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_MODEL_ID = "facebook/nllb-200-distilled-600M"


def _flag(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "").strip())
    except (TypeError, ValueError):
        return default


def _has_weights(path: Path) -> bool:
    """True when the directory already holds a usable model snapshot."""
    if not path.is_dir():
        return False
    for pattern in ("*.safetensors", "*.bin"):
        if any(path.glob(pattern)):
            return True
    return False


MODEL_ID = os.getenv("MODEL_NAME", DEFAULT_MODEL_ID).strip() or DEFAULT_MODEL_ID

# Local snapshot directory. When it already contains weights we load from disk
# and never touch the network again. Relative paths resolve against the repo root.
_model_path_raw = os.getenv("MODEL_PATH", "").strip()
if _model_path_raw:
    MODEL_PATH = Path(_model_path_raw).expanduser()
    if not MODEL_PATH.is_absolute():
        MODEL_PATH = (BASE_DIR / MODEL_PATH).resolve()
else:
    MODEL_PATH = BASE_DIR / "models" / "nllb-200-distilled-600M"

HAS_LOCAL_WEIGHTS = _has_weights(MODEL_PATH)

# Offline by default once the snapshot exists; override with OFFLINE=0.
OFFLINE = _flag("OFFLINE", HAS_LOCAL_WEIGHTS)

# "auto" picks CUDA when torch reports a usable device, otherwise CPU.
DEVICE = os.getenv("DEVICE", "auto").strip().lower()

# Refuse to boot with the placeholder key from .env.example.
PLACEHOLDER_KEY = "replace-me-with-a-long-random-string"
API_SECRET_KEY = os.getenv("API_SECRET_KEY", "").strip()

# Request shaping. MAX_INPUT_CHARS=0 disables the hard cap.
MAX_INPUT_CHARS = _int("MAX_INPUT_CHARS", 5000)
# NLLB is comfortable well inside 1024 tokens; 400 chars is a safe chunk size
# for both CJK and Latin scripts.
CHUNK_CHARS = _int("CHUNK_CHARS", 400)
CHUNK_CHARS = max(80, CHUNK_CHARS)

MAX_NEW_TOKENS = _int("MAX_NEW_TOKENS", 512)
NUM_BEAMS = max(1, _int("NUM_BEAMS", 1))

CORS_ORIGINS = [
    o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()
] or ["*"]

# Which engine serves /translate.
#   nllb (default) -> 109 named languages, fast, weaker on Uyghur/Tibetan
#   hymt           -> 37 languages, better on Chinese minority languages
#                      short sentences, but it can run past the translation
#   hymt3          -> 102 languages, best Uyghur/ZH/EN quality, accepts a
#                     glossary; slowest of the three on 8 GB of VRAM
BACKEND = os.getenv("BACKEND", "nllb").strip().lower() or "nllb"

_hy_path_raw = os.getenv("HYMT_MODEL_PATH", "").strip()
if _hy_path_raw:
    HYMT_MODEL_PATH = Path(_hy_path_raw).expanduser()
    if not HYMT_MODEL_PATH.is_absolute():
        HYMT_MODEL_PATH = (BASE_DIR / HYMT_MODEL_PATH).resolve()
else:
    HYMT_MODEL_PATH = BASE_DIR / "models" / "HY-MT1.5-1.8B"

HYMT_HAS_WEIGHTS = _has_weights(HYMT_MODEL_PATH)

_hy3_path_raw = os.getenv("HYMT3_MODEL_PATH", "").strip()
if _hy3_path_raw:
    HYMT3_MODEL_PATH = Path(_hy3_path_raw).expanduser()
    if not HYMT3_MODEL_PATH.is_absolute():
        HYMT3_MODEL_PATH = (BASE_DIR / HYMT3_MODEL_PATH).resolve()
else:
    HYMT3_MODEL_PATH = BASE_DIR / "models" / "Hy-MT3-1.8B"

HYMT3_HAS_WEIGHTS = _has_weights(HYMT3_MODEL_PATH)

# Optional terminology file: {"source phrase": "preferred rendering"}.
# Only the Hunyuan engines use it (it is injected into the prompt), and a
# missing or broken file just means "no glossary".
_gloss_raw = os.getenv("GLOSSARY_FILE", "").strip()
if _gloss_raw:
    GLOSSARY_FILE = Path(_gloss_raw).expanduser()
    if not GLOSSARY_FILE.is_absolute():
        GLOSSARY_FILE = (BASE_DIR / GLOSSARY_FILE).resolve()
else:
    GLOSSARY_FILE = BASE_DIR / "models" / "glossary.json"


def load_glossary() -> dict:
    """Read the optional glossary as {target_code: {source: preferred}}.

    Accepted shapes:
      {"eng_Latn": {"kawap": "kebab"}, "zho_Hans": {"kawap": "kao rou"}}
      {"kawap": "kebab"}          <- legacy flat form, treated as English only

    Grouping by target matters: a flat file leaks English terms into Chinese
    output ("a bowl of fried rice noodles" came back half-English before this).
    Never raises.
    """
    try:
        if not GLOSSARY_FILE.is_file():
            return {}
        import json

        data = json.loads(GLOSSARY_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {}
        out = {}
        for key, value in data.items():
            key = str(key).strip()
            if isinstance(value, dict):
                pairs = {
                    str(k).strip(): str(v).strip()
                    for k, v in value.items()
                    if str(k).strip() and str(v).strip()
                }
                if pairs:
                    out[key] = pairs
            elif key and str(value).strip():
                out.setdefault("eng_Latn", {})[key] = str(value).strip()
        return out
    except Exception:
        return {}


def describe() -> dict:
    """Small dict used by /health so you can see what the process picked up."""
    return {
        "backend": BACKEND,
        "model_id": MODEL_ID,
        "model_path": str(MODEL_PATH),
        "model_on_disk": HAS_LOCAL_WEIGHTS,
        "hymt_path": str(HYMT_MODEL_PATH),
        "hymt_on_disk": HYMT_HAS_WEIGHTS,
        "hymt3_path": str(HYMT3_MODEL_PATH),
        "hymt3_on_disk": HYMT3_HAS_WEIGHTS,
        "glossary_file": str(GLOSSARY_FILE),
        "glossary_size": sum(len(v) for v in load_glossary().values()),
        "offline": OFFLINE,
        "device_preference": DEVICE,
        "max_input_chars": MAX_INPUT_CHARS,
        "chunk_chars": CHUNK_CHARS,
        "num_beams": NUM_BEAMS,
    }
