"""MMS-1B-all speech engine for Uyghur, on CPU, loaded only when needed.

Why this exists:
  Whisper has no Uyghur, Dolphin is locked to Chinese, and the small community
  Uyghur finetunes collapse into loops. Meta's MMS-1B-all does ship a dedicated
  `uig-script_arabic` adapter and, on this machine, produced coherent Uyghur:

      سسەر مۇ كڭگۇ سېنغا نىشىمنى ئاشىق يۆرەكنى مۇھەببەتنىڭ ...

  Cost: 3.86 GB of weights and RTF 0.55-0.70 on 8 CPU threads. It therefore runs
  on CPU (no VRAM) and loads lazily on the first Uyghur request, so a user who
  only translates Chinese text never pays for it.

Limits: single language (Uyghur, Arabic script). Singing and music are not
recognised -- the public Uyghur datasets available here are mostly songs.

Environment:
    MMS_MODEL_DIR     folder with model.safetensors, adapter.uig-script_arabic.*,
                      vocabs/uig-script_arabic.txt (default models/mms-1b-all)
    MMS_LANG          adapter name (default uig-script_arabic)
    MMS_THREADS       torch CPU threads (default 8)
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
MMS_DIR = pathlib.Path(os.getenv("MMS_MODEL_DIR") or (_BASE_DIR / "models" / "mms-1b-all"))
if not MMS_DIR.is_absolute():
    MMS_DIR = (_BASE_DIR / MMS_DIR).resolve()
MMS_LANG = os.getenv("MMS_LANG") or "uig-script_arabic"
SAMPLE_RATE = 16000

# Identifiers the UI or API may send for Uyghur.
UYGHUR_CODES = {"ug", "uig", "uyghur", "uighur", "ug-cn", "uig-arab", "ug_arab"}

_model = None
_processor = None
_lock = threading.Lock()
_loading = False


class MmsUnavailable(RuntimeError):
    """Raised when the Uyghur engine is requested but cannot be used."""


def wants_uyghur(language: Optional[str]) -> bool:
    return (language or "").strip().lower().replace("_", "-") in UYGHUR_CODES


def available() -> bool:
    """True when the weights and adapter are on disk (does not load them)."""
    weights = MMS_DIR / "model.safetensors"
    adapter = MMS_DIR / ("adapter.%s.safetensors" % MMS_LANG)
    vocab = MMS_DIR / "vocabs" / ("%s.txt" % MMS_LANG)
    try:
        import torch  # noqa: F401
        import transformers  # noqa: F401
    except Exception:  # noqa: BLE001
        return False
    return weights.is_file() and adapter.is_file() and vocab.is_file()


def status() -> Dict[str, Any]:
    return {
        "mms_available": available(),
        "mms_model_dir": str(MMS_DIR),
        "mms_lang": MMS_LANG,
        "mms_loaded": _model is not None,
        "mms_languages": ["ug"],
        "mms_device": "cpu",
    }


def _decode_to_float32(data: bytes):
    try:
        import av
    except Exception as exc:  # noqa: BLE001
        raise MmsUnavailable("PyAV is required to decode audio: " + str(exc)) from exc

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
    if peak > 1.0:
        samples = samples / 32768.0
    return samples, SAMPLE_RATE


def _load():
    """Load weights once. 1B fp32 needs about 4 GB of RAM, so failures are loud."""
    global _model, _processor, _loading
    with _lock:
        if _model is not None:
            return _model, _processor
        if _loading:
            raise MmsUnavailable("The Uyghur model is still loading, try again shortly.")
        if not available():
            raise MmsUnavailable(
                "Uyghur weights/adapter missing in %s. Need model.safetensors, "
                "adapter.%s.safetensors and vocabs/%s.txt." % (MMS_DIR, MMS_LANG, MMS_LANG)
            )
        _loading = True
        try:
            import torch
            from transformers import AutoProcessor, Wav2Vec2ForCTC

            torch.set_grad_enabled(False)
            try:
                torch.set_num_threads(int(os.getenv("MMS_THREADS", "8") or 8))
            except Exception:  # noqa: BLE001
                pass
            logger.info("Loading MMS Uyghur adapter %s from %s (cpu)", MMS_LANG, MMS_DIR)
            _processor = AutoProcessor.from_pretrained(
                str(MMS_DIR), target_lang=MMS_LANG, local_files_only=True
            )
            _model = Wav2Vec2ForCTC.from_pretrained(
                str(MMS_DIR), target_lang=MMS_LANG, local_files_only=True
            ).eval()
            logger.info("MMS Uyghur ready (vocab=%d)", len(_processor.tokenizer))
        except Exception as exc:  # noqa: BLE001
            _model, _processor = None, None
            raise MmsUnavailable("Failed to load the Uyghur model: %r" % (exc,)) from exc
        finally:
            _loading = False
        return _model, _processor


def transcribe(data: bytes, device: str = "cpu", language: Optional[str] = None) -> Dict[str, Any]:
    """Transcribe Uyghur speech. `device` is ignored: this engine stays on CPU."""
    if language and not wants_uyghur(language):
        raise ValueError(
            "The MMS engine only serves Uyghur; got %r. Route other languages to "
            "whisper or dolphin." % language
        )
    import torch

    samples, sr = _decode_to_float32(data)
    model, processor = _load()
    feats = processor(samples, sampling_rate=sr, return_tensors="pt")
    with torch.no_grad():
        logits = model(**feats).logits
    ids = torch.argmax(logits, dim=-1)
    text = (processor.batch_decode(ids)[0] or "").strip()

    duration = float(len(samples)) / float(sr)
    return {
        "text": text,
        "segments": [{"start": 0.0, "end": duration, "text": text}],
        "language": "ug",
        "language_probability": None,
        "duration": duration,
        "device": "cpu",
        "engine": "mms",
    }
