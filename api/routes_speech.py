"""Speech surface: audio in, text out; text in, audio out.

Both halves are optional. A text-only deployment answers 503 with an install hint
until ``api/requirements-asr.txt`` is installed, and the TTS half degrades the same
way when no engine is present.
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile
from starlette.concurrency import run_in_threadpool

try:  # package import
    from . import asr, engines, langid, tts
    from .config import MAX_NEW_TOKENS, NUM_BEAMS
    from .langs import ISO_TO_CODE, to_code
    from .schemas import SpeakRequest
    from .security import require_key
except ImportError:  # script import from inside api/
    import asr  # type: ignore
    import engines  # type: ignore
    import langid  # type: ignore
    import tts  # type: ignore
    from config import MAX_NEW_TOKENS, NUM_BEAMS  # type: ignore
    from langs import ISO_TO_CODE, to_code  # type: ignore
    from schemas import SpeakRequest  # type: ignore
    from security import require_key  # type: ignore

logger = logging.getLogger(__name__)

router = APIRouter()

_DECODE_FAILURES = (
    "invalid data",
    "decode",
    "could not",
    "no such file",
    "invalid argument",
    "unsupported",
)


def install_hint() -> str:
    return (
        "Speech-to-text is not installed. Run: "
        r".\.venv\Scripts\python.exe -m pip install -r api\requirements-asr.txt"
    )


def _audio_status(exc: Exception) -> int:
    """A corrupt upload is the caller's fault (422), not a server fault (500)."""
    message = str(exc).lower()
    return 422 if any(token in message for token in _DECODE_FAILURES) else 500


def _audio_detail(exc: Exception) -> str:
    if _audio_status(exc) == 422:
        return (
            "Could not decode this audio. Supported containers: wav, mp3, m4a, "
            "ogg, webm, flac. Original error: %s" % exc
        )
    return "Speech recognition error: %s" % exc


async def _listen(data: bytes, device: str, language):
    """Run the speech model and map its failures onto HTTP status codes."""
    try:
        return await run_in_threadpool(asr.transcribe, data, device, language)
    except asr.ASRUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except asr.UnsupportedLanguage as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.error("Speech recognition error: %s", exc)
        raise HTTPException(status_code=_audio_status(exc), detail=_audio_detail(exc))


@router.post("/transcribe")
async def transcribe(
    request: Request,
    file: UploadFile = File(...),
    language: Optional[str] = Query(None, description="Force a source language, e.g. zh, en"),
    api_key: str = Depends(require_key),
):
    """Audio in, transcript out."""
    if not asr.available():
        raise HTTPException(status_code=503, detail=install_hint())
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty upload.")
    return await _listen(data, request.app.state.device, language)


@router.post("/transcribe-translate")
async def transcribe_translate(
    request: Request,
    file: UploadFile = File(...),
    target_lang: str = Query("english", description="Target language name or ISO code"),
    source_lang: Optional[str] = Query(None),
    language: Optional[str] = Query(None, description="Force the speech model's language"),
    api_key: str = Depends(require_key),
):
    """Audio in, translation out: speech model -> chunked translator."""
    state = request.app.state
    if not asr.available():
        raise HTTPException(status_code=503, detail=install_hint())
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty upload.")

    heard = await _listen(data, state.device, language)
    text = heard.get("text") or ""
    if not text:
        raise HTTPException(status_code=422, detail="No speech detected in the upload.")

    source = None
    if source_lang:
        source = ISO_TO_CODE.get(source_lang, to_code(source_lang))
    elif heard.get("language"):
        # The speech model actually heard the audio; its guess beats a text
        # heuristic on short clips and on Uyghur.
        source = ISO_TO_CODE.get(str(heard["language"]), None)
    if not source:
        source, _confidence = langid.detect(text)

    target = ISO_TO_CODE.get(target_lang, to_code(target_lang))
    translated = await run_in_threadpool(
        engines.translate,
        state,
        getattr(state, "tokenizer", None),
        getattr(state, "model", None),
        text,
        source,
        target,
        state.device,
        MAX_NEW_TOKENS,
        NUM_BEAMS,
        None,
    )
    return {
        "transcript": text,
        "translated_text": translated,
        "source_lang": source,
        "target_lang": target,
        "segments": heard.get("segments", []),
        "asr_language": heard.get("language"),
        "asr_device": heard.get("device"),
    }


@router.post("/speak")
async def speak(request: SpeakRequest, api_key: str = Depends(require_key)):
    """Text in, spoken audio out (audio/wav)."""
    try:
        result = await run_in_threadpool(
            tts.synthesize, request.text, request.language, request.voice
        )
    except tts.UnsupportedTtsLanguage as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except tts.TtsUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.error("Speech synthesis error: %s", exc)
        raise HTTPException(status_code=500, detail=f"Speech synthesis error: {exc}")

    headers = {
        "X-TTS-Engine": str(result.get("engine")),
        "X-TTS-Voice": str(result.get("voice")),
        "X-TTS-Language": str(result.get("language")),
        "X-TTS-Duration": str(result.get("duration")),
        "X-Characters": str(result.get("chars")),
        "X-TTS-Clone-Ms": str(result.get("clone_ms", "")),
        "X-TTS-Clone-Ok": "" if "clone_ok" not in result else ("1" if result["clone_ok"] else "0"),
        "X-TTS-Clone-Skipped": str(result.get("clone_skipped", "")),
    }
    return Response(content=result["audio"], media_type="audio/wav", headers=headers)
