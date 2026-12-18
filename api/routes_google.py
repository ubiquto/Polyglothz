"""Google Cloud Translation compatibility layer.

Some clients — mobile SDKs, browser extensions, scripts written against Google's
docs — cannot be pointed at a custom JSON shape. These routes speak Google's, so
swapping the base URL is the only change they need.

Two quirks are preserved on purpose because existing clients already see them:
validation errors raised inside the handlers surface as 500 (the handlers wrap
everything, including HTTPException), and ``zh-TW``/``iw`` stay out of the language
lists while remaining valid as inputs.
"""

import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool

try:  # package import
    from . import engines, langid
    from .langs import CODE_TO_ISO, ISO_TO_CODE, RTL_CODES, code_to_iso, iso_to_code
    from .security import require_key
except ImportError:  # script import from inside api/
    import engines  # type: ignore
    import langid  # type: ignore
    from langs import (  # type: ignore
        CODE_TO_ISO,
        ISO_TO_CODE,
        RTL_CODES,
        code_to_iso,
        iso_to_code,
    )
    from security import require_key  # type: ignore

logger = logging.getLogger(__name__)

router = APIRouter()

# Tags Google still answers to but no longer advertises, so they are inputs only.
_HIDDEN_TAGS = {"zh-TW", "iw"}


def _advertised_tags() -> List[str]:
    return [tag for tag in ISO_TO_CODE if tag not in _HIDDEN_TAGS]


def _wants_json(request: Request) -> bool:
    return "application/json" in request.headers.get("Content-Type", "")


def _multi(form, key: str) -> List[str]:
    """Read every value for ``key`` from a parsed form.

    Repeated fields arrive as a list; Starlette exposes them through ``getlist``
    (``getall`` on some forks), so probe instead of assuming one name.
    """
    for method in ("getall", "getlist"):
        reader = getattr(form, method, None)
        if callable(reader):
            return list(reader(key) or [])
    value = form.get(key) if hasattr(form, "get") else None
    return [value] if value else []


async def _read_form_or_json(request: Request) -> dict:
    """Normalise JSON and form bodies into one dict with ``q`` always a list."""
    if _wants_json(request):
        data = await request.json()
        query = data.get("q", [])
        if isinstance(query, str):
            query = [query]
        data = dict(data)
        data["q"] = query
        return data
    form = await request.form()
    return {
        "q": _multi(form, "q"),
        "target": form.get("target"),
        "source": form.get("source"),
        "format": form.get("format", "text"),
        "model": form.get("model"),
    }


@router.get("/language/translate/v2/languages")
async def list_languages(target: Optional[str] = None, api_key: str = Depends(require_key)):
    return {"data": {"languages": [{"language": tag} for tag in _advertised_tags()]}}


@router.post("/language/translate/v2/detect")
async def detect_language(request: Request, api_key: str = Depends(require_key)):
    try:
        data = await _read_form_or_json(request)
        texts = data.get("q") or []
        if not texts:
            raise HTTPException(status_code=400, detail="No text provided for detection")

        detections = []
        for text in texts:
            code, confidence = langid.detect(text)
            detections.append({
                "language": code_to_iso(code),
                "isReliable": confidence > 0.7,
                "confidence": confidence,
            })
        return {"data": {"detections": [detections]}}
    except Exception as exc:
        logger.error("Google language detection error: %s", exc)
        raise HTTPException(status_code=500, detail=f"Language detection error: {exc}")


@router.post("/language/translate/v2")
async def translate(request: Request, api_key: str = Depends(require_key)):
    state = request.app.state
    if not engines.ready(state):
        raise HTTPException(status_code=503, detail="Translation model not loaded")

    try:
        data = await _read_form_or_json(request)
        texts: List[str] = data.get("q") or []
        target_tag = data.get("target")
        source_tag = data.get("source")
        model_name = data.get("model")

        if not texts:
            raise HTTPException(status_code=400, detail="No text provided for translation")
        if not target_tag:
            raise HTTPException(status_code=400, detail="Target language must be specified")

        target = iso_to_code(target_tag)
        params = engines.generation_params(target in RTL_CODES, getattr(state, "device", "cpu") == "cuda")
        tokenizer = getattr(state, "tokenizer", None)
        model = getattr(state, "model", None)
        device = getattr(state, "device", "cpu")

        translations: List[str] = []
        detected: List[Optional[str]] = []
        for text in texts:
            if not text or not text.strip():
                translations.append("")
                detected.append(None)
                continue

            if source_tag:
                source = iso_to_code(source_tag)
            else:
                guess, confidence = langid.detect(text)
                source = guess
                detected.append(code_to_iso(guess))
                logger.info("Detected language: %s with confidence: %s", guess, confidence)

            translations.append(await run_in_threadpool(
                engines.translate,
                state, tokenizer, model, text, source, target, device,
                params.get("max_new_tokens", engines.DEFAULT_MAX_NEW_TOKENS),
                params.get("num_beams"),
                params.get("no_repeat_ngram_size"),
            ))

        objects = []
        for index, translation in enumerate(translations):
            entry = {
                "translatedText": translation,
                "model": model_name or "nllb-200-distilled-600M",
            }
            if not source_tag and index < len(detected) and detected[index]:
                entry["detectedSourceLanguage"] = detected[index]
            objects.append(entry)

        return {"data": {"translations": objects}}
    except Exception as exc:
        logger.error("Google translation error: %s", exc)
        raise HTTPException(status_code=500, detail=f"Translation error: {exc}")


# --- v3 ---------------------------------------------------------------------
@router.post("/v3/projects/{project_id}/locations/{location}:translateText")
async def translate_text_v3(
    project_id: str,
    location: str,
    request: Request,
    api_key: str = Depends(require_key),
):
    state = request.app.state
    if not engines.ready(state):
        raise HTTPException(status_code=503, detail="Translation model not loaded")

    try:
        data = await request.json()
        contents = data.get("contents", [])
        if not contents:
            raise HTTPException(status_code=400, detail="No text provided for translation")

        target_tag = data.get("targetLanguageCode")
        if not target_tag:
            raise HTTPException(status_code=400, detail="Target language must be specified")

        source_tag = data.get("sourceLanguageCode")
        model_label = f"projects/{project_id}/locations/{location}/models/general/nllb-200-distilled-600M"

        target = iso_to_code(target_tag)
        params = engines.generation_params(target in RTL_CODES, getattr(state, "device", "cpu") == "cuda")
        tokenizer = getattr(state, "tokenizer", None)
        model = getattr(state, "model", None)
        device = getattr(state, "device", "cpu")

        results = []
        for text in contents:
            if not text or not text.strip():
                results.append({"translatedText": "", "model": model_label})
                continue

            detected_source = None
            if source_tag:
                source = iso_to_code(source_tag)
            else:
                guess, confidence = langid.detect(text)
                source = guess
                detected_source = code_to_iso(guess)
                logger.info("Detected language: %s with confidence: %s", guess, confidence)

            translated = await run_in_threadpool(
                engines.translate,
                state, tokenizer, model, text, source, target, device,
                params.get("max_new_tokens", engines.DEFAULT_MAX_NEW_TOKENS),
                params.get("num_beams"),
                params.get("no_repeat_ngram_size"),
            )
            entry = {"translatedText": translated, "model": model_label}
            if detected_source:
                entry["detectedLanguageCode"] = detected_source
            results.append(entry)

        return {"translations": results}
    except Exception as exc:
        logger.error("Google v3 translation error: %s", exc)
        raise HTTPException(status_code=500, detail=f"Translation error: {exc}")


@router.post("/v3/projects/{project_id}/locations/{location}:detectLanguage")
async def detect_language_v3(
    project_id: str,
    location: str,
    request: Request,
    api_key: str = Depends(require_key),
):
    try:
        data = await request.json()
        content = data.get("content")
        if not content:
            raise HTTPException(status_code=400, detail="No text provided for detection")

        code, confidence = langid.detect(content)
        return {"languages": [{"languageCode": CODE_TO_ISO.get(code, "en"), "confidence": confidence}]}
    except Exception as exc:
        logger.error("Google v3 language detection error: %s", exc)
        raise HTTPException(status_code=500, detail=f"Language detection error: {exc}")


@router.get("/v3/projects/{project_id}/locations/{location}/supportedLanguages")
async def supported_languages_v3(
    project_id: str,
    location: str,
    display_language_code: Optional[str] = None,
    api_key: str = Depends(require_key),
):
    return {
        "languages": [
            {"languageCode": tag, "supportSource": True, "supportTarget": True}
            for tag in _advertised_tags()
        ]
    }
