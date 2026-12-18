"""Request and response bodies.

Field names are part of the public contract — the Android client, the bundled web
UI and anything pointed at the Google-compatible routes all read them — so they
are fixed here and nowhere else.
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel


# --- native API -------------------------------------------------------------
class TranslationRequest(BaseModel):
    text: str
    source_lang: Optional[str] = None
    target_lang: str


class TranslateToRequest(BaseModel):
    text: str
    source_lang: Optional[str] = None


class DetectionRequest(BaseModel):
    text: str


class TranslationResponse(BaseModel):
    translated_text: str
    detected_language: Optional[str] = None
    source_lang: str
    target_lang: str
    source_lang_iso: Optional[str] = None
    target_lang_iso: Optional[str] = None
    detected_language_iso: Optional[str] = None


class DetectionResponse(BaseModel):
    detected_language: str
    confidence: float


class ISODetectionResponse(BaseModel):
    language_code: str
    script_code: Optional[str] = None
    full_code: str
    confidence: float


class LanguagesResponse(BaseModel):
    languages: Dict[str, str]


class SpeakRequest(BaseModel):
    text: str
    language: Optional[str] = None
    voice: Optional[str] = None


# --- Google-compatible API --------------------------------------------------
class GoogleTranslateRequest(BaseModel):
    q: str
    target: str
    source: Optional[str] = None
    format: Optional[str] = "text"
    model: Optional[str] = None


class GoogleTranslateResponse(BaseModel):
    data: Dict[str, Any]


class GoogleDetectRequest(BaseModel):
    q: List[str]


class GoogleLanguagesRequest(BaseModel):
    target: Optional[str] = None
