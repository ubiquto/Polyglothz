"""Dolphin CTC speech engine (Chinese only) on the sherpa-onnx runtime.

Why this exists next to the Whisper adapter:
  * 99 MB int8 instead of 3.1 GB, loads in about a second.
  * Around 40x faster than large-v3 on CPU (RTF 0.02 vs 0.8) and more
    accurate on Mandarin, punctuation included.
  * sherpa-onnx runs on Windows, Android and iOS unchanged, so this is the
    engine that can later ship inside the Android build.

Known limit, measured on this machine: the sherpa-onnx Dolphin export is
locked to Chinese. English audio transcribes to an empty string, so never
route another language here.

Environment:
    DOLPHIN_MODEL_DIR  model folder holding model.int8.onnx + tokens.txt
                       (default models/sherpa-dolphin-base)
    DOLPHIN_THREADS    decode threads (default 4)
"""
from __future__ import annotations

import io
import logging
import os
import pathlib
import threading
from typing import Any, Dict, Optional

import numpy as np

logger = logging.getLogger(__name__)

_BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
DOLPHIN_DIR = pathlib.Path(
    os.getenv("DOLPHIN_MODEL_DIR") or (_BASE_DIR / "models" / "sherpa-dolphin-base")
)
if not DOLPHIN_DIR.is_absolute():
    DOLPHIN_DIR = (_BASE_DIR / DOLPHIN_DIR).resolve()

SAMPLE_RATE = 16000

# Codes that may be sent here. Anything else is a routing mistake.
SUPPORTED_LANGUAGES = {"zh", "cmn", "zh-cn", "zh-hans", "chinese", "chinese_simplified"}

_rec: Optional[Any] = None
_lock = threading.Lock()


class DolphinUnavailable(RuntimeError):
    """Raised when the engine is requested but its files are missing."""


class DolphinLanguageError(ValueError):
    """Raised when a non-Chinese language is routed to this engine."""


def available() -> bool:
    try:
        import sherpa_onnx  # noqa: F401
    except Exception:  # noqa: BLE001
        return False
    return (DOLPHIN_DIR / "model.int8.onnx").is_file()


def status() -> Dict[str, Any]:
    return {
        "dolphin_available": available(),
        "dolphin_model_dir": str(DOLPHIN_DIR),
        "dolphin_model_loaded": _rec is not None,
        "dolphin_languages": ["zh"],
    }


def _decode_to_float32(data: bytes):
    """Decode any container ffmpeg knows (wav/webm/opus/mp3/m4a) to 16 kHz mono."""
    try:
        import av
    except Exception as exc:  # noqa: BLE001
        raise DolphinUnavailable("PyAV is required to decode audio: " + str(exc)) from exc

    chunks = []
    with av.open(io.BytesIO(data)) as container:
        if not container.streams.audio:
            raise ValueError("The upload has no audio stream.")
        stream = container.streams.audio[0]
        resampler = av.AudioResampler(format="flt", layout="mono", rate=SAMPLE_RATE)
        for frame in container.decode(stream):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1))
        for out in resampler.resample(None):
            chunks.append(out.to_ndarray().reshape(-1))

    if not chunks:
        raise ValueError("No audio samples could be decoded.")
    samples = np.concatenate(chunks).astype("float32")
    peak = float(np.max(np.abs(samples))) if samples.size else 0.0
    if peak > 1.0:  # some decoders hand back int16-scaled floats
        samples = samples / 32768.0
    return samples, SAMPLE_RATE


def _load_model():
    global _rec
    with _lock:
        if _rec is not None:
            return _rec
        import sherpa_onnx

        model = DOLPHIN_DIR / "model.int8.onnx"
        tokens = DOLPHIN_DIR / "tokens.txt"
        if not model.is_file() or not tokens.is_file():
            raise DolphinUnavailable(
                "Dolphin model missing in %s (need model.int8.onnx + tokens.txt)."
                % DOLPHIN_DIR
            )
        threads = int(os.getenv("DOLPHIN_THREADS", "4") or 4)
        logger.info("Loading Dolphin CTC from %s (cpu, %d threads)", DOLPHIN_DIR, threads)
        _rec = sherpa_onnx.OfflineRecognizer.from_dolphin_ctc(
            model=str(model),
            tokens=str(tokens),
            num_threads=threads,
            provider="cpu",
        )
        return _rec


def transcribe(data: bytes, device: str = "cpu", language: Optional[str] = None) -> Dict[str, Any]:
    """Transcribe Chinese audio. `device` is accepted for interface parity."""
    lang = (language or "").strip().lower().replace("_", "-")
    if lang and lang not in SUPPORTED_LANGUAGES:
        raise DolphinLanguageError(
            "The Dolphin engine only handles Chinese; got %r. Use the whisper engine "
            "for other languages." % language
        )

    samples, sr = _decode_to_float32(data)
    rec = _load_model()
    stream = rec.create_stream()
    stream.accept_waveform(sr, samples)
    rec.decode_stream(stream)
    text = (stream.result.text or "").strip()

    duration = float(len(samples)) / float(sr)
    return {
        "text": text,
        "segments": [{"start": 0.0, "end": duration, "text": text}],
        "language": "zh",
        "language_probability": None,
        "duration": duration,
        "device": "cpu",
        "engine": "dolphin",
    }
