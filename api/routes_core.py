"""Native JSON surface: translate, detect, describe.

These routes are what the Android client and the bundled web UI call. Field names
in the responses are part of the contract.
"""

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool

try:  # package import
    from . import asr, engines, hymt, hymt3, langid, tts
    from .config import BACKEND, MAX_NEW_TOKENS, NUM_BEAMS, describe as describe_config
    from .langs import ISO_TO_CODE, NAME_TO_CODE, RTL_CODES, code_to_iso, to_code
    from .schemas import (
        DetectionRequest,
        DetectionResponse,
        ISODetectionResponse,
        TranslateToRequest,
        TranslationRequest,
        TranslationResponse,
    )
    from .security import HEADER_NAME, require_key
except ImportError:  # script import from inside api/
    import asr  # type: ignore
    import engines  # type: ignore
    import hymt  # type: ignore
    import hymt3  # type: ignore
    import langid  # type: ignore
    import tts  # type: ignore
    from config import BACKEND, MAX_NEW_TOKENS, NUM_BEAMS  # type: ignore
    from config import describe as describe_config  # type: ignore
    from langs import ISO_TO_CODE, NAME_TO_CODE, RTL_CODES, code_to_iso, to_code  # type: ignore
    from schemas import (  # type: ignore
        DetectionRequest,
        DetectionResponse,
        ISODetectionResponse,
        TranslateToRequest,
        TranslationRequest,
        TranslationResponse,
    )
    from security import HEADER_NAME, require_key  # type: ignore

logger = logging.getLogger(__name__)

router = APIRouter()


def _resolve_code(value: str) -> str:
    """ISO tag or language name -> NLLB code, preferring the ISO table."""
    return ISO_TO_CODE.get(value, to_code(value))


def _state_of(request: Request) -> Any:
    return request.app.state


@router.get("/")
async def root(api_key: str = Depends(require_key)):
    return {
        "message": "NLLB Translation API (Google Compatible)",
        "authentication": "API Key required",
        "header": HEADER_NAME,
        "ui": "/ui/",
        "docs": "/docs",
        "config": describe_config(),
    }


@router.get("/health")
async def health(request: Request):
    """Liveness probe. Unauthenticated and instant: it never touches a model."""
    state = _state_of(request)
    loaded = engines.ready(state)
    return {
        "status": "ok" if loaded else "loading",
        "model_loaded": loaded,
        "device": getattr(state, "device", None),
        "model_source": getattr(state, "model_source", None),
        **describe_config(),
        **asr.status(),
        **tts.status(),
    }


@router.get("/languages")
async def languages(request: Request, api_key: str = Depends(require_key)):
    """Language table plus the codes the loaded engine cannot produce.

    ``unsupported`` lets a client grey out entries instead of collecting a 400.
    """
    state = _state_of(request)
    unsupported = []
    engine3 = getattr(state, "hymt3", None)
    engine = getattr(state, "hymt", None)
    # supports() is a module-level capability table on both engines, not a method
    # on the loaded instance.
    if engine3 is not None:
        unsupported = [name for name, code in NAME_TO_CODE.items() if not hymt3.supports(code)]
    elif engine is not None:
        unsupported = [name for name, code in NAME_TO_CODE.items() if not hymt.supports(code)]
    return {
        "languages": NAME_TO_CODE,
        "backend": BACKEND,
        "unsupported": unsupported,
    }


async def _translate_one(
    state: Any,
    text: str,
    source_tag: str,
    target_tag: str,
    forced_source: bool,
) -> TranslationResponse:
    """Shared body for /translate and /translate-to/{language}.

    ``forced_source`` mirrors "the caller pinned source_lang" — when true there is
    no detection step and no detected_language in the response.
    """
    tokenizer = getattr(state, "tokenizer", None)
    model = getattr(state, "model", None)
    device = getattr(state, "device", "cpu")

    if not engines.ready(state):
        raise HTTPException(status_code=503, detail="Translation model not loaded")

    target_lang = _resolve_code(target_tag)
    detected_language = None
    if forced_source:
        source_lang = _resolve_code(source_tag)
    else:
        detected_language, confidence = langid.detect(text)
        source_lang = detected_language
        logger.info("Detected language: %s with confidence: %s", detected_language, confidence)

    if not text or not text.strip():
        return TranslationResponse(
            translated_text="",
            detected_language=None if forced_source else detected_language,
            source_lang=source_lang,
            target_lang=target_lang,
            source_lang_iso=code_to_iso(source_lang),
            target_lang_iso=code_to_iso(target_lang),
            detected_language_iso=code_to_iso(detected_language) if detected_language else None,
        )

    params = engines.generation_params(target_lang in RTL_CODES, device == "cuda")
    translated = await run_in_threadpool(
        engines.translate,
        state, tokenizer, model, text, source_lang, target_lang, device,
        params.get("max_new_tokens", engines.DEFAULT_MAX_NEW_TOKENS),
        params.get("num_beams"),
        params.get("no_repeat_ngram_size"),
    )

    if not translated:
        logger.error("Empty translation result for: %.100s...", text)
        raise HTTPException(
            status_code=500,
            detail="Translation failed: empty result. Try with a shorter text or different language pair.",
        )

    return TranslationResponse(
        translated_text=translated,
        detected_language=None if forced_source else detected_language,
        source_lang=source_lang,
        target_lang=target_lang,
        source_lang_iso=code_to_iso(source_lang),
        target_lang_iso=code_to_iso(target_lang),
        detected_language_iso=code_to_iso(detected_language) if detected_language else None,
    )


@router.post("/translate", response_model=TranslationResponse)
async def translate(
    request: TranslationRequest,
    http_request: Request,
    api_key: str = Depends(require_key),
):
    try:
        return await _translate_one(
            _state_of(http_request),
            request.text,
            request.source_lang or "",
            request.target_lang,
            bool(request.source_lang),
        )
    except HTTPException:
        # 413 on oversized input and friends must reach the client unchanged.
        raise
    except Exception as exc:
        logger.error("Translation error: %s", exc)
        raise HTTPException(status_code=500, detail=f"Translation error: {exc}")


@router.post("/translate-to/{language}", response_model=TranslationResponse)
async def translate_to(
    language: str,
    request: TranslateToRequest,
    http_request: Request,
    api_key: str = Depends(require_key),
):
    try:
        return await _translate_one(
            _state_of(http_request),
            request.text,
            request.source_lang or "",
            language,
            bool(request.source_lang),
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Translation error: %s", exc)
        raise HTTPException(status_code=500, detail=f"Translation error: {exc}")


@router.post("/detect-language", response_model=DetectionResponse)
async def detect(request: DetectionRequest, api_key: str = Depends(require_key)):
    try:
        code, confidence = langid.detect(request.text)
        return DetectionResponse(detected_language=code, confidence=confidence)
    except Exception as exc:
        logger.error("Language detection error: %s", exc)
        raise HTTPException(status_code=500, detail=f"Language detection error: {exc}")


@router.post("/detect-language-iso", response_model=ISODetectionResponse)
async def detect_iso(request: DetectionRequest, api_key: str = Depends(require_key)):
    try:
        code, confidence = langid.detect(request.text)
        iso = code_to_iso(code)
        script = code.split("_")[1] if "_" in code else None
        logger.info(
            "Detected language: NLLB=%s, ISO=%s, Script=%s with confidence: %s",
            code, iso, script, confidence,
        )
        return ISODetectionResponse(
            language_code=iso,
            script_code=script,
            full_code=code,
            confidence=confidence,
        )
    except Exception as exc:
        logger.error("Language detection error: %s", exc)
        raise HTTPException(status_code=500, detail=f"Language detection error: {exc}")
