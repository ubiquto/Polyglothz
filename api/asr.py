"""Speech-to-text adapter, optional.

The translation service is text-only; this module is the single place where a
speech model is plugged in. It is deliberately lazy: importing `api.asr` costs
nothing, and `faster_whisper` is only imported the first time someone actually
posts audio. Without the optional dependencies the endpoints answer 503 with an
install hint instead of failing at boot.

Install (optional, ~1-2 GB of wheels + weights):
    .\\.venv\\Scripts\\python.exe -m pip install -r api/requirements-asr.txt
    # then fetch a model once, e.g.
    .\\.venv\\Scripts\\python.exe -c "from faster_whisper import download_model; download_model('small', output_dir='models/faster-whisper-small')"

Environment:
    ASR_MODEL_PATH   local faster-whisper snapshot (default models/faster-whisper-small)
    ASR_COMPUTE_TYPE int8 on CPU, float16 on GPU (default: auto by device)
"""
from __future__ import annotations

import logging
import os
import pathlib
import tempfile
import threading
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
_DEFAULT_ASR_DIR = _BASE_DIR / "models" / "faster-whisper-large-v3"

ASR_MODEL_PATH = pathlib.Path(os.getenv("ASR_MODEL_PATH") or _DEFAULT_ASR_DIR)
if not ASR_MODEL_PATH.is_absolute():
    ASR_MODEL_PATH = (_BASE_DIR / ASR_MODEL_PATH).resolve()

_model: Optional[Any] = None
_model_lock = threading.Lock()

# Whisper's own language codes are mostly ISO-639-1, with a few extras. Anything
# outside this set must become None (auto-detect) rather than a code the model
# rejects at runtime.
_WHISPER_LANGS = {
    "af", "am", "ar", "as", "az", "ba", "be", "bg", "bn", "bo", "br", "bs", "ca",
    "cs", "cy", "da", "de", "el", "en", "es", "et", "eu", "fa", "fi", "fo", "fr",
    "gl", "gu", "ha", "haw", "he", "hi", "hr", "ht", "hu", "hy", "id", "is", "it",
    "ja", "jw", "ka", "kk", "km", "kn", "ko", "la", "lb", "ln", "lo", "lt", "lv",
    "mg", "mi", "mk", "ml", "mn", "mr", "ms", "mt", "my", "ne", "nl", "nn", "no",
    "oc", "pa", "pl", "ps", "pt", "ro", "ru", "sa", "sd", "si", "sk", "sl", "sn",
    "so", "sq", "sr", "su", "sv", "sw", "ta", "te", "tg", "th", "tk", "tl", "tr",
    "tt", "uk", "ur", "uz", "vi", "yi", "yo", "zh",
}

# Languages people ask for that this engine cannot actually do. Whisper's 99
# supported codes do not include Uyghur (verified against faster-whisper 1.2.1,
# which raises "not a valid language code" for ug). Forcing it silently used to
# turn into auto-detect, which then returned Arabic or Uzbek text for Uyghur
# audio -- a wrong transcript is worse than a clear refusal.
_KNOWN_UNSUPPORTED = {"ug", "uyg", "uig", "uyghur", "uighur"}

# NLLB / UI identifiers that do not look like a bare ISO code.
_ALIASES = {
    "chinese": "zh",
    "chinese_simplified": "zh",
    "chinese_traditional": "zh",
    "zh-cn": "zh",
    "zh-tw": "zh",
    "uyghur": "ug",
    "english": "en",
    "kazakh": "kk",
    "mongolian": "mn",
    "tibetan": "bo",
    "japanese": "ja",
    "korean": "ko",
    "russian": "ru",
    "french": "fr",
    "german": "de",
    "spanish": "es",
    "arabic": "ar",
    "persian": "fa",
    "urdu": "ur",
    "uzbek": "uz",
    "turkish": "tr",
}

_NLLB_PREFIX = {
    "zho": "zh", "uig": "ug", "eng": "en", "kaz": "kk", "mon": "mn", "bod": "bo",
    "jpn": "ja", "kor": "ko", "rus": "ru", "fra": "fr", "deu": "de", "spa": "es",
    "ara": "ar", "pes": "fa", "urd": "ur", "uzn": "uz", "tur": "tr", "hin": "hi",
}


def normalise_language(value: Optional[str]) -> Optional[str]:
    """Map a UI / NLLB / ISO identifier onto a code Whisper accepts.

    Returns None for "guess it", which is also what an unknown value deserves:
    a wrong forced language is worse than auto-detection. Uyghur raises
    UnsupportedLanguage instead of silently degrading, because the model has no
    such language and auto-detect returns nonsense for it.
    """
    if not value:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    low = raw.lower().replace(" ", "_")
    if low in ("auto", "detect", "none"):
        return None
    if low in _KNOWN_UNSUPPORTED:
        raise UnsupportedLanguage(low)
    if low in _ALIASES:
        low = _ALIASES[low]
    if low in _KNOWN_UNSUPPORTED:
        raise UnsupportedLanguage(low)
    if "_" in low:
        head = low.split("_", 1)[0]
        if head in _KNOWN_UNSUPPORTED:
            raise UnsupportedLanguage(head)
        if head in _NLLB_PREFIX:
            return _NLLB_PREFIX[head]
        low = head
    if low in _WHISPER_LANGS:
        return low
    return None



class ASRUnavailable(RuntimeError):
    """Raised when speech support is requested but not installed."""


class UnsupportedLanguage(RuntimeError):
    """Raised when the requested language cannot be served by any engine."""

    def __init__(self, code: str, hint: str = ""):
        self.code = code
        self.hint = hint or (
            "Speech recognition for this language is not available offline yet. "
            "Uyghur in particular is not covered by Whisper (which has no 'ug' "
            "code), nor by the Dolphin or Omnilingual models tested here."
        )
        super().__init__(self.hint)


def available() -> bool:
    """True when the optional speech stack can be imported."""
    try:
        import faster_whisper  # noqa: F401
    except Exception:  # noqa: BLE001 - a broken CUDA build should not crash the API
        return False
    return True


def status() -> Dict[str, Any]:
    info: Dict[str, Any] = {
        "asr_available": available(),
        "asr_engine_mode": (os.getenv("ASR_ENGINE") or "auto").strip().lower(),
        "asr_model_path": str(ASR_MODEL_PATH),
        "asr_model": ASR_MODEL_PATH.name,
        "asr_model_on_disk": ASR_MODEL_PATH.exists(),
        "asr_model_loaded": _model is not None,
        "asr_supported_languages": {
            "whisper": "99 Whisper codes (no 'ug' / Uyghur)",
            "dolphin": "zh only",
            "mms": "ug only (Uyghur, Arabic script)",
        },
        "asr_unavailable_languages": [] if _mms_ready("ug") else sorted(_KNOWN_UNSUPPORTED),
    }
    try:
        info.update(_import_dolphin().status())
    except Exception:  # noqa: BLE001
        info.update({"dolphin_available": False})
    try:
        info.update(_import_mms().status())
    except Exception:  # noqa: BLE001
        info.update({"mms_available": False})
    return info


def _load_model(device: str):
    global _model
    with _model_lock:
        if _model is not None:
            return _model
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:  # pragma: no cover - depends on install
            raise ASRUnavailable(
                "Speech-to-text is not installed. Run: "
                r".\.venv\Scripts\python.exe -m pip install -r api\requirements-asr.txt"
            ) from exc

        # Never let the loader hit the network: an offline deployment that
        # quietly downloads on first use is not offline. Point at a real
        # snapshot or fail with instructions.
        if not ASR_MODEL_PATH.exists():
            raise ASRUnavailable(
                "Speech model not found at %s. Download it once, see "
                "docs/offline-deployment.md section 9." % ASR_MODEL_PATH
            )

        source = str(ASR_MODEL_PATH)
        if device == "cuda":
            compute_type = os.getenv("ASR_COMPUTE_TYPE") or "int8_float16"
        else:
            compute_type = os.getenv("ASR_COMPUTE_TYPE") or "int8"
        logger.info("Loading speech model from %s (%s on %s)", source, compute_type, device)
        try:
            _model = WhisperModel(source, device=device, compute_type=compute_type)
            _model._fpt_device = device  # type: ignore[attr-defined]
        except Exception as exc:  # noqa: BLE001
            # cuDNN / driver mismatch is common on laptop GPUs. Speech on CPU is
            # slow but correct, and far better than a 500 on every upload.
            if device == "cuda":
                logger.warning(
                    "CUDA speech load failed (%s); falling back to CPU int8.", exc
                )
                _model = WhisperModel(source, device="cpu", compute_type="int8")
                _model._fpt_device = "cpu"  # type: ignore[attr-defined]
            else:
                raise
        return _model


def _import_dolphin():
    """Import the Dolphin module whether we run as a package or as scripts."""
    try:
        from . import asr_dolphin  # type: ignore
    except ImportError:
        import asr_dolphin  # type: ignore
    return asr_dolphin


def _import_mms():
    """Import the MMS Uyghur module whether we run as a package or as scripts."""
    try:
        from . import asr_mms  # type: ignore
    except ImportError:
        import asr_mms  # type: ignore
    return asr_mms


def _mms_ready(language: Optional[str]) -> bool:
    try:
        m = _import_mms()
    except Exception:  # noqa: BLE001
        return False
    try:
        return m.wants_uyghur(language) and m.available()
    except Exception:  # noqa: BLE001
        return False


def _pick_engine(language: Optional[str]) -> str:
    """Choose which speech engine serves this request.

    ASR_ENGINE=whisper|dolphin|auto (default auto). Auto sends explicit Chinese
    to Dolphin -- 99 MB, RTF ~0.02, better punctuation -- and everything else
    to Whisper, which is the only one here that can auto-detect a language.
    """
    mode = (os.getenv("ASR_ENGINE") or "auto").strip().lower()

    # Uyghur is the one language Whisper cannot do at all; MMS covers it when its
    # weights are present, on CPU, so it never competes for VRAM.
    if mode in ("auto", "mms") and _mms_ready(language):
        return "mms"

    if mode in ("whisper", "dolphin", "mms"):
        return mode
    lang = (language or "").strip().lower().replace("_", "-")
    if lang in ("zh", "zh-cn", "zh-hans", "cmn", "chinese", "chinese_simplified"):
        try:
            if _import_dolphin().available():
                return "dolphin"
        except Exception:  # noqa: BLE001 - a missing engine just means whisper
            pass
    return "whisper"


def transcribe(data: bytes, device: str = "cpu", language: Optional[str] = None) -> Dict[str, Any]:
    """Transcribe raw audio bytes into segments of plain text.

    Returns {"text": str, "segments": [{"start": float, "end": float, "text": str}]}.
    Sentence splitting for translation happens upstream in api/chunking.py, so the
    segments here stay as the model produced them.
    """
    engine = _pick_engine(language)
    if engine == "mms":
        return _import_mms().transcribe(data, device, language)
    if engine == "dolphin":
        return _import_dolphin().transcribe(data, device, language)

    model = _load_model(device)
    whisper_lang = normalise_language(language)

    suffix = ".wav"
    if data[:4] == b"RIFF":
        suffix = ".wav"
    elif data[:4] == b"fLaC":
        suffix = ".flac"
    elif data[:4] == b"OggS":
        suffix = ".ogg"
    elif data[:3] == b"ID3" or data[:2] == b"\xff\xfb":
        suffix = ".mp3"
    elif len(data) > 12 and data[4:8] == b"ftyp":
        suffix = ".m4a"
    elif data[:4] == b"\x1a\x45\xdf\xa3":
        suffix = ".webm"  # what Chrome's MediaRecorder hands us

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(data)
        tmp_path = tmp.name

    try:
        raw_segments, info = model.transcribe(
            tmp_path,
            language=whisper_lang,
            vad_filter=True,          # silero-vad, keeps timestamps sane on long files
            beam_size=5,
        )
        segments: List[Dict[str, Any]] = [
            {"start": float(s.start), "end": float(s.end), "text": s.text.strip()}
            for s in raw_segments
        ]
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass

    # Uyghur, Chinese and Japanese do not use spaces between words.
    joiner = "" if (whisper_lang or getattr(info, "language", "")) in (
        "zh", "ja", "ug", "yue",
    ) else " "
    return {
        "text": joiner.join(s["text"] for s in segments).strip(),
        "segments": segments,
        "language": getattr(info, "language", whisper_lang),
        "language_probability": getattr(info, "language_probability", None),
        "duration": getattr(info, "duration", None),
        "device": getattr(model, "_fpt_device", device),
    }

