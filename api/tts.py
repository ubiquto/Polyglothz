"""Offline text-to-speech.

Two backends, picked per language:

* Uyghur (Arabic script) and Kazakh (Cyrillic): Meta MMS-TTS, a VITS model,
  138 MB of weights each, 16 kHz mono output, runs on GPU or CPU.
* Chinese and English: the Windows SAPI voices that already ship with the OS,
  so a full round-trip works with nothing extra to download.

Both paths return 16-bit mono PCM inside a WAV container.
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from typing import Any, Dict, Optional, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Resident RVC worker (api/voice_worker.py) that repaints any voice into the
# trained user timbre. Optional: when it is down the raw MMS/SAPI voice is used.
VOICE_WORKER_URL = os.getenv("VOICE_WORKER_URL", "http://127.0.0.1:8011").rstrip("/")
CLONE_TRIGGERS = {"clone", "user", "mine", "myvoice", "my-voice"}
# The trained timbre only ever heard Uyghur and Kazakh. Repainting Chinese or
# English through it turns into a buzzing, lisping artefact, so those two keep
# the stock OS voice. Override with TTS_CLONE_LANGS when a wider model exists.
CLONE_LANGS = {
    part.strip().lower()
    for part in (os.getenv("TTS_CLONE_LANGS") or "ug,kk").split(",")
    if part.strip()
}
# Uyghur source sits ~3 semitones below the user's speaking pitch; the MMS
# Kazakh voice is already in range. Values verified by ear on the 200-epoch model.
CLONE_PITCH = {"ug": 2, "kk": 0, "zh": 0, "en": 0}

# Uyghur voice: the Coqui VITS checkpoint (single male speaker, 120 Hz) is raised
# ten semitones inside its own worker and comes out at ~218 Hz, i.e. a female
# register. The worker lives in .venv-coqui because coqui-tts pins its own torch
# and transformers build; the stock MMS voice stays behind it as the fallback.
COQUI_UG_URL = os.getenv("COQUI_UG_URL", "http://127.0.0.1:8012").rstrip("/")
COQUI_UG_ENABLED = (os.getenv("TTS_UG_ENGINE") or "auto").strip().lower() != "mms"

# Piper is the offline voice engine for Kazakh, Chinese and English: one ONNX
# per voice, CPU only, no torch, and the same files work on Android through
# sherpa-onnx. Each entry keeps the folder, the speaker index inside a
# multi-speaker model, and the file name we expect after a download.
def _resolve_dir(value: str, fallback: str) -> str:
    """Relative paths in .env are relative to the project, not the process CWD."""
    path = (value or "").strip()
    if not path:
        path = fallback
    return path if os.path.isabs(path) else os.path.join(ROOT, path)


def _env_int(name: str, fallback: int) -> int:
    try:
        return int((os.getenv(name) or "").strip() or fallback)
    except ValueError:
        return fallback


# MeloTTS Korean is the native Korean voice. The MMS Korean checkpoint was
# trained on uroman-latinised input and never stopped sounding accented, so it
# now sits behind this one. Speaker 0 is the calm female voice measured at
# ~215 Hz; 1-5 are also female, 214-240 Hz.
MELO_KO_SPEAKER = _env_int("TTS_MELO_KO_SPEAKER", 0)
MELO_JA_SPEAKER = _env_int("TTS_MELO_JA_SPEAKER", 0)
MELO_SPEAKERS = {"ko": MELO_KO_SPEAKER, "ja": MELO_JA_SPEAKER}
KOREAN_CODES = {"ko", "kor", "korean", "ko-kr", "kr"}
JAPANESE_CODES = {"ja", "jpn", "japanese", "ja-jp"}


PIPER_VOICES: Dict[str, Dict[str, Any]] = {
    "kk": {
        "dir": _resolve_dir(os.getenv("TTS_PIPER_KK_DIR", ""), os.path.join("models", "piper-kk")),
        "speaker": _env_int("TTS_PIPER_KK_SPEAKER", 1),
        "onnx": "kk_KZ-issai-high.onnx",
    },
    "zh": {
        "dir": _resolve_dir(os.getenv("TTS_PIPER_ZH_DIR", ""), os.path.join("models", "piper-zh")),
        "speaker": _env_int("TTS_PIPER_ZH_SPEAKER", 0),
        "onnx": "zh_CN-huayan-medium.onnx",
    },
    "en": {
        "dir": _resolve_dir(os.getenv("TTS_PIPER_EN_DIR", ""), os.path.join("models", "piper-en")),
        "speaker": _env_int("TTS_PIPER_EN_SPEAKER", 0),
        "onnx": "en_US-lessac-high.onnx",
    },
}

# Kept for the A/B scripts and status output written before the registry existed.
PIPER_KK_DIR = PIPER_VOICES["kk"]["dir"]
PIPER_KK_SPEAKER = PIPER_VOICES["kk"]["speaker"]
PIPER_KK_ONNX = PIPER_VOICES["kk"]["onnx"]
PIPER_KK_CONFIG = PIPER_KK_ONNX + ".json"


def _piper_spec(language: str) -> Dict[str, Any]:
    """Registry entry for a voice, with a generic default for unlisted languages.

    Any language missing from PIPER_VOICES is looked up as models/piper-<code>;
    drop a Piper ONNX there and it becomes speakable without a code change.
    """
    if language in PIPER_VOICES:
        return PIPER_VOICES[language]
    upper = language.upper().replace("-", "_")
    return {
        "dir": _resolve_dir(
            os.getenv("TTS_PIPER_%s_DIR" % upper, ""),
            os.path.join("models", "piper-%s" % language),
        ),
        "speaker": _env_int("TTS_PIPER_%s_SPEAKER" % upper, 0),
        "onnx": "",
    }


def piper_languages() -> list:
    """Languages that currently have a usable Piper voice on disk."""
    found = [lang for lang in PIPER_VOICES if piper_ready(lang)]
    try:
        for name in os.listdir(os.path.join(ROOT, "models")):
            if name.startswith("piper-") and len(name) > 6:
                code = name[6:]
                if code not in PIPER_VOICES and piper_ready(code):
                    found.append(code)
    except OSError:
        pass
    return sorted(set(found))
# Measured on the ISSAI corpus: semitones that bring each speaker onto the
# approved timbre (about 129 Hz). Only used when TTS_CLONE_PITCH_KK_PIPER is unset.
PIPER_KK_PITCH = {0: -1, 1: 3, 2: -8, 3: -8, 4: -8, 5: -6}


def clone_pitch_kk_piper() -> int:
    raw = os.getenv("TTS_CLONE_PITCH_KK_PIPER", "").strip()
    if raw:
        try:
            return int(raw)
        except ValueError:
            pass
    return PIPER_KK_PITCH.get(PIPER_KK_SPEAKER, 0)

# The web UI sends the language *name* it got from /languages ("russian"), not an
# ISO code, so a Piper voice folder keyed by ISO code needs this bridge. Codes
# keep working too: anything already two letters passes through untouched.
NAME_TO_ISO = {
    "acehnese": "ace", "afrikaans": "af", "akan": "ak", "albanian": "sq",
    "amharic": "am", "arabic": "ar", "armenian": "hy", "assamese": "as",
    "asturian": "ast", "awadhi": "awa", "azerbaijani": "az", "bambara": "bm",
    "basque": "eu", "belarusian": "be", "bengali": "bn", "bhojpuri": "bho",
    "bosnian": "bs", "bulgarian": "bg", "burmese": "my", "catalan": "ca",
    "cebuano": "ceb", "central kurdish": "ckb", "chinese simplified": "zh",
    "chinese traditional": "zh", "croatian": "hr", "czech": "cs", "danish": "da",
    "dutch": "nl", "dyula": "dyu", "english": "en", "esperanto": "eo",
    "estonian": "et", "ewe": "ee", "filipino": "fil", "finnish": "fi",
    "french": "fr", "fulah": "ff", "galician": "gl", "georgian": "ka",
    "german": "de", "greek": "el", "guarani": "gn", "gujarati": "gu",
    "haitian creole": "ht", "hausa": "ha", "hebrew": "he", "hindi": "hi",
    "hungarian": "hu", "icelandic": "is", "igbo": "ig", "indonesian": "id",
    "irish": "ga", "italian": "it", "japanese": "ja", "javanese": "jv",
    "kannada": "kn", "kazakh": "kk", "khmer": "km", "korean": "ko",
    "lao": "lo", "latvian": "lv", "lithuanian": "lt", "luxembourgish": "lb",
    "macedonian": "mk", "maithili": "mai", "malagasy": "mg", "malay": "ms",
    "malayalam": "ml", "maltese": "mt", "manipuri": "mni", "marathi": "mr",
    "mongolian": "mn", "nepali": "ne", "northern sotho": "nso",
    "norwegian": "no", "nyanja": "ny", "oriya": "or", "oromo": "om",
    "pashto": "ps", "persian": "fa", "polish": "pl", "portuguese": "pt",
    "punjabi": "pa", "romanian": "ro", "russian": "ru", "scottish gaelic": "gd",
    "serbian": "sr", "shona": "sn", "sindhi": "sd", "sinhala": "si",
    "slovak": "sk", "slovenian": "sl", "somali": "so", "spanish": "es",
    "swahili": "sw", "swedish": "sv", "tamil": "ta", "telugu": "te",
    "thai": "th", "turkish": "tr", "ukrainian": "uk", "urdu": "ur",
    "uyghur": "ug", "uzbek": "uz", "vietnamese": "vi", "welsh": "cy",
    "wolof": "wo", "yoruba": "yo", "zulu": "zu",
}


def piper_language_of(code: str) -> str:
    """Map whatever the caller sent onto the code that names a Piper folder."""
    key = (code or "").strip().lower().replace("-", " ").replace("_", " ")
    key = " ".join(key.split())
    return NAME_TO_ISO.get(key, code)


UYGHUR_CODES = {"ug", "uig", "uyghur", "uighur", "ug-cn", "ug-arab", "uig-arab"}
KAZAKH_CODES = {"kk", "kaz", "kazakh", "kk-kz", "kaz-cyrl"}
CHINESE_CODES = {"zh", "zh-cn", "zh-hans", "zh-hant", "zh-tw", "cmn", "chinese"}
ENGLISH_CODES = {"en", "eng", "english", "en-us", "en-gb"}

# Voices present on a stock Chinese Windows install. Missing entries fall back
# to whatever the system default happens to be.
SAPI_VOICES = {
    "zh": "Microsoft Huihui Desktop",
    "en": "Microsoft Zira Desktop",
}

# Windows speech packs (Settings > Time & language > Speech) add real offline
# voices for ja-JP, ko-KR, de-DE and dozens more. Enumerate them once at runtime
# so a language installed by the user works without touching the code again.
_SAPI_CACHE: Dict[str, Any] = {"at": 0.0, "map": {}}

_SAPI_LIST_SCRIPT = r"""Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
foreach ($v in $synth.GetInstalledVoices()) {
  $info = $v.VoiceInfo
  Write-Output ("{0}|{1}" -f $info.Name, $info.Culture.Name)
}
$synth.Dispose()
"""


def _sapi_voice_map(ttl: float = 900.0) -> Dict[str, str]:
    """{culture or base language -> installed voice name}, cached for a while."""
    now = time.time()
    cached = _SAPI_CACHE.get("map") or {}
    if cached and now - float(_SAPI_CACHE.get("at") or 0.0) < ttl:
        return cached
    mapping: Dict[str, str] = {}
    if _sapi_available():
        try:
            done = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command",
                 _SAPI_LIST_SCRIPT],
                capture_output=True,
                timeout=90,
            )
            for line in (done.stdout or b"").decode("utf-8", "replace").splitlines():
                if "|" not in line:
                    continue
                name, culture = line.rsplit("|", 1)
                name, culture = name.strip(), culture.strip().lower()
                if not name or not culture:
                    continue
                mapping.setdefault(culture, name)
                mapping.setdefault(culture.split("-")[0], name)
        except (OSError, subprocess.SubprocessError):
            pass
    _SAPI_CACHE["map"] = mapping
    _SAPI_CACHE["at"] = now
    return mapping


def sapi_languages() -> list:
    """Base language codes Windows can speak right now."""
    return sorted({key for key in _sapi_voice_map() if len(key) <= 3})


def _sapi_voice_for(lang: Optional[str]) -> str:
    """Exact installed voice name for a language, or "" to use the default one."""
    code = str(lang or "").strip().lower().replace("_", "-")
    if code in SAPI_VOICES:
        return SAPI_VOICES[code]
    mapping = _sapi_voice_map()
    return mapping.get(code) or mapping.get(code.split("-")[0]) or ""

# MMS-TTS checkpoints are named by a three-letter code that is not the ISO one,
# so a language folder (models/mms-tts-<code>) needs this bridge. Used only for
# languages Piper has no voice for; whichever folder exists wins.
MMS_ISO = {
    "ak": "aka", "am": "amh", "ar": "ara", "as": "asm", "bm": "bam",
    "bg": "bul", "bn": "ben", "ca": "cat", "ceb": "ceb", "ee": "ewe",
    "el": "ell", "es": "spa", "fa": "fas", "ff": "ful", "fi": "fin",
    "fil": "tgl", "fr": "fra", "gu": "guj", "ha": "hau", "he": "heb",
    "hi": "hin", "ht": "hat", "hu": "hun", "id": "ind", "kk": "kaz",
    "km": "khm", "kn": "kan", "ko": "kor", "ky": "kir", "lo": "lao",
    "mai": "mai", "mg": "mlg", "ml": "mal", "mn": "mon", "mr": "mar",
    "ms": "zlm", "my": "mya", "nl": "nld", "om": "orm", "or": "ory",
    "pa": "pan", "pl": "pol", "pt": "por", "ro": "ron", "ru": "rus",
    "sn": "sna", "so": "som", "sq": "sqi", "sv": "swe", "sw": "swh",
    "ta": "tam", "te": "tel", "th": "tha", "tr": "tur", "uk": "ukr",
    "vi": "vie", "yo": "yor",
}


def mms_languages() -> list:
    """ISO codes whose MMS-TTS folder is on disk and looks complete."""
    back = {code: iso for iso, code in MMS_ISO.items()}
    found = []
    try:
        for name in os.listdir(os.path.join(ROOT, "models")):
            if not name.startswith("mms-tts-") or name in ("mms-tts-uig", "mms-tts-kaz"):
                continue
            folder = os.path.join(ROOT, "models", name)
            if os.path.isfile(os.path.join(folder, "model.safetensors")) and \
                    os.path.isfile(os.path.join(folder, "config.json")) and \
                    not _mms_needs_romanization("mms-" + name[len("mms-tts-"):]):
                code = name[len("mms-tts-"):]
                found.append(back.get(code, code))
    except OSError:
        pass
    return sorted(found)


def mms_kind_of(code: str) -> str:
    """ISO code -> the MMS folder suffix, or "" when MMS has no voice for it."""
    iso = piper_language_of(code)
    return MMS_ISO.get(iso, "")


_UROMAN = None


def _romanize_korean(text: str) -> str:
    """Romanise Hangul the way the MMS Korean checkpoint was trained.

    uroman is the reference implementation; the table in api/hangul.py is only a
    fallback for machines where the wheel is missing. The table used to differ on
    final consonants (annyeothaseyo vs annyeonghaseyo), which is exactly what made
    the voice sound accented, so uroman wins whenever it imports.
    """
    global _UROMAN
    if _UROMAN is None:
        try:
            import uroman as _module
            _UROMAN = _module.Uroman()
        except Exception:
            _UROMAN = False
    if _UROMAN:
        try:
            return _UROMAN.romanize_string(text)
        except Exception:
            pass
    try:
        from api.hangul import romanize
    except ImportError:
        from hangul import romanize
    return romanize(text)


def _mms_romanizer(kind: str):
    """The callable that turns raw script into the latin form this model wants.

    Only Korean has one: its MMS build was trained on uroman output, and Korean
    romanisation is mechanical, so we can reproduce it locally. Any other
    uroman-trained checkpoint (Amharic) stays unsupported rather than returning an
    empty token sequence.
    """
    if kind == "mms-kor":
        return _romanize_korean
    return None


def _mms_needs_romanization(kind: str) -> bool:
    """True when the checkpoint expects uroman input we cannot produce offline."""
    path = os.path.join(_model_dir(kind), "tokenizer_config.json")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            wanted = bool(json.load(handle).get("is_uroman"))
    except (OSError, ValueError):
        return False
    return wanted and _mms_romanizer(kind) is None


def mms_ready(kind: str) -> bool:
    if not kind:
        return False
    folder = _model_dir(kind)
    if not os.path.isfile(os.path.join(folder, "model.safetensors")):
        return False
    return not _mms_needs_romanization(kind)


def _melo_engine():
    """The vendored MeloTTS wrapper, imported the same way as api/hangul.py."""
    try:
        from api import melo_engine
    except ImportError:
        import melo_engine
    return melo_engine


def melo_ready(language: str = "ko") -> bool:
    """True when both the MeloTTS checkpoint and its BERT are on disk."""
    try:
        return _melo_engine().available(language)
    except Exception:
        return False


def melo_languages() -> list:
    try:
        return _melo_engine().languages()
    except Exception:
        return []


_COQUI_STATE = {"ready": False, "checked": 0.0, "info": {}}


def coqui_ug_info(refresh: bool = False, ttl: float = 5.0) -> Dict[str, Any]:
    """Probe the resident Uyghur worker; cached for a few seconds.

    The worker paints a male VITS model up ten semitones, so "ready" here means a
    female-register Uyghur voice is available right now, not merely installed.
    """
    import json
    import time
    import urllib.request

    if not COQUI_UG_ENABLED:
        return {"ready": False, "disabled": True}
    now = time.time()
    if not refresh and _COQUI_STATE["checked"] and now - _COQUI_STATE["checked"] < ttl:
        return _COQUI_STATE["info"]
    info: Dict[str, Any] = {"ready": False}
    try:
        with urllib.request.urlopen(COQUI_UG_URL + "/health", timeout=2.5) as response:
            payload = json.loads(response.read().decode("utf-8"))
        info = {
            "ready": bool(payload.get("ready")),
            "engine": payload.get("engine"),
            "pitch": payload.get("pitch"),
            "load_seconds": payload.get("load_seconds"),
            "error": payload.get("error"),
        }
    except Exception as exc:  # noqa: BLE001 - a stopped worker is a normal state
        info = {"ready": False, "error": "%s: %s" % (type(exc).__name__, exc)}
    _COQUI_STATE.update(ready=bool(info.get("ready")), checked=now, info=info)
    return info


def coqui_ready() -> bool:
    return bool(coqui_ug_info().get("ready"))


DEFAULT_DIRS = {
    "uig": os.path.join(ROOT, "models", "mms-tts-uig"),
    "kaz": os.path.join(ROOT, "models", "mms-tts-kaz"),
}

ENV_DIRS = {
    "uig": ("TTS_UIG_DIR", "TTS_MODEL_DIR_UIG"),
    "kaz": ("TTS_KAZ_DIR", "TTS_MODEL_DIR_KAZ"),
}

_cache: Dict[str, Dict[str, Any]] = {}
_loading: set = set()
_lock = threading.Lock()


class TtsUnavailable(Exception):
    """The voice for this language cannot be produced right now."""


class UnsupportedTtsLanguage(Exception):
    """No engine covers this language at all."""


def _model_dir(kind: str) -> str:
    # Generic MMS folders carry the language code in the kind itself
    # ("mms-rus" -> models/mms-tts-rus), so no registry entry is needed.
    if kind.startswith("mms-") and kind not in DEFAULT_DIRS:
        code = kind[4:]
        env = os.getenv("TTS_MMS_%s_DIR" % code.upper(), "").strip()
        if env:
            return env if os.path.isabs(env) else os.path.join(ROOT, env)
        return os.path.join(ROOT, "models", "mms-tts-%s" % code)
    for key in ENV_DIRS.get(kind, ()):
        value = os.getenv(key, "").strip()
        if value:
            return value if os.path.isabs(value) else os.path.join(ROOT, value)
    return DEFAULT_DIRS[kind]


def _device_preference() -> str:
    return os.getenv("TTS_DEVICE", "auto").strip().lower() or "auto"


def available() -> bool:
    """True when at least one backend can speak."""
    return (
        bool(_cache)
        or any(piper_ready(lang) for lang in PIPER_VOICES)
        or any(os.path.isdir(_model_dir(k)) for k in DEFAULT_DIRS)
        or _sapi_available()
    )


def _sapi_available() -> bool:
    return sys.platform.startswith("win")


def _piper_paths(language: str = "kk") -> Tuple[str, str]:
    """Return (onnx, config) for a Piper voice, honouring whatever is on disk."""
    spec = _piper_spec(language)
    folder = spec["dir"]
    preferred = os.path.join(folder, spec["onnx"]) if spec["onnx"] else ""
    if preferred and os.path.isfile(preferred):
        return preferred, preferred + ".json"
    # Fall back to the first voice in the folder so a re-download under another
    # name (e.g. a different tier) does not need a code change.
    try:
        for name in sorted(os.listdir(folder)):
            if name.endswith(".onnx"):
                candidate = os.path.join(folder, name)
                return candidate, candidate + ".json"
    except OSError:
        pass
    return preferred or os.path.join(folder, "voice.onnx"), \
        (preferred or os.path.join(folder, "voice.onnx")) + ".json"


_piper_importable_cache = None


def _piper_importable() -> bool:
    """Whether the piper runtime is installed. Cached: with 60 voices on disk this
    is asked once per folder, and importlib's find_spec is not free."""
    global _piper_importable_cache
    if _piper_importable_cache is None:
        import importlib.util

        _piper_importable_cache = (
            importlib.util.find_spec("piper_tts") is not None
            or importlib.util.find_spec("piper") is not None
        )
    return _piper_importable_cache


def piper_ready(language: str = "kk") -> bool:
    """True when the ONNX body, its config and the piper runtime are all present."""
    onnx, config = _piper_paths(language)
    if not (os.path.isfile(onnx) and os.path.isfile(config)):
        return False
    return _piper_importable()


def kaz_engine() -> str:
    """Which Kazakh source is in force: "piper" when installed, else "mms"."""
    preference = (os.getenv("TTS_KAZ_ENGINE") or "auto").strip().lower()
    if preference in ("mms", "mms-kaz", "mms_kaz"):
        return "mms"
    return "piper" if piper_ready("kk") else "mms"


def resolve(language: Optional[str]) -> Tuple[str, str]:
    """Map a language name/code onto ("piper"|"mms"|"sapi", engine language key)."""
    if not language:
        raise UnsupportedTtsLanguage(
            "Pick a language for the voice, for example ug, kk, zh or en."
        )
    code = str(language).strip().lower().replace("_", "-")
    if code in UYGHUR_CODES:
        # Coqui VITS raised ten semitones is the female Uyghur voice; the MMS
        # checkpoint (male, 120 Hz) only stands in while the worker is down.
        return ("coqui", "ug") if coqui_ready() else ("mms", "uig")
    if code in KAZAKH_CODES:
        return ("piper", "kk") if kaz_engine() == "piper" else ("mms", "kaz")
    if code in CHINESE_CODES:
        return ("piper", "zh") if piper_ready("zh") else ("sapi", "zh")
    if code in ENGLISH_CODES:
        return ("piper", "en") if piper_ready("en") else ("sapi", "en")
    # Korean: MeloTTS is the native voice; MMS only stands in if its weights are
    # missing. MeloTTS reads Hangul directly, so no romanisation is involved.
    if code in KOREAN_CODES and melo_ready("ko"):
        return "melo", "ko"
    # Japanese has no Piper voice and the Windows speech pack would not install;
    # MeloTTS Japanese reads kana/kanji directly.
    if code in JAPANESE_CODES and melo_ready("ja"):
        return "melo", "ja"
    # Anything else: a Piper voice dropped into models/piper-<code> is enough.
    # The UI sends names ("russian"), the API sends codes ("ru"); try both.
    lang = piper_language_of(code)
    if piper_ready(lang):
        return "piper", lang
    # A native Windows voice beats MMS: it was recorded for this language, so it
    # has no romanisation accent. MMS stays behind it as the portable fallback.
    if _sapi_available() and _sapi_voice_for(lang):
        return "sapi", lang
    # Second engine: MMS-TTS covers languages the Piper mirror does not carry.
    kind = mms_kind_of(code)
    if kind and mms_ready("mms-" + kind):
        return "mms", "mms-" + kind
    raise UnsupportedTtsLanguage(
        "No offline voice for '%s'. Installed: Piper %s / MMS %s / Windows %s. "
        "Uyghur (ug) runs on MMS-TTS with your cloned timbre."
        % (language, ", ".join(piper_languages()) or "none",
           ", ".join(mms_languages()) or "none",
           ", ".join(sapi_languages()) or "none")
    )


def _load(kind: str) -> Dict[str, Any]:
    """Load a VITS voice once; concurrent callers get a clear message, not a hang."""
    with _lock:
        cached = _cache.get(kind)
        if cached:
            return cached
        if kind in _loading:
            raise TtsUnavailable(
                "The %s voice is still loading, try again in a few seconds." % kind
            )
        _loading.add(kind)
    try:
        import torch
        from transformers import AutoTokenizer, VitsModel

        path = _model_dir(kind)
        if not os.path.isdir(path):
            raise TtsUnavailable(
                "Voice weights not found at %s. See docs/tts.md for the download list." % path
            )
        tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
        model = VitsModel.from_pretrained(path, local_files_only=True)
        model.eval()

        preference = _device_preference()
        device = "cuda" if preference == "auto" and torch.cuda.is_available() else preference
        if device == "auto":
            device = "cpu"
        try:
            model = model.to(device)
        except Exception:
            model = model.to("cpu")
            device = "cpu"

        record = {
            "tokenizer": tokenizer,
            "model": model,
            "sample_rate": int(getattr(model.config, "sampling_rate", 16000)),
            "device": device,
        }
        with _lock:
            _cache[kind] = record
        return record
    except TtsUnavailable:
        raise
    except Exception as exc:
        raise TtsUnavailable("Could not load the %s voice: %s" % (kind, exc))
    finally:
        with _lock:
            _loading.discard(kind)


_SENTENCE_SPLIT = re.compile(r"(?<=[.!?۔؟؛;。！？\n])")


def _split(text: str, limit: int = 180) -> list:
    """VITS attention degrades on very long input, so speak sentence by sentence."""
    pieces = [p.strip() for p in _SENTENCE_SPLIT.split(text) if p.strip()]
    out = []
    for piece in pieces:
        while len(piece) > limit:
            out.append(piece[:limit])
            piece = piece[limit:]
        if piece:
            out.append(piece)
    return out or [text.strip()]


def _pcm_to_wav(samples, sample_rate: int) -> bytes:
    import numpy as np

    pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype(np.int16)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(int(sample_rate))
        handle.writeframes(pcm.tobytes())
    return buffer.getvalue()


def _synthesize_mms(kind: str, text: str) -> Dict[str, Any]:
    import numpy as np
    import torch

    record = _load(kind)
    tokenizer = record["tokenizer"]
    model = record["model"]
    device = record["device"]
    sample_rate = record["sample_rate"]
    romanize = _mms_romanizer(kind)

    chunks = []
    gap = np.zeros(int(sample_rate * 0.12), dtype=np.float32)
    with torch.no_grad():
        for sentence in _split(text):
            if romanize:
                # mms-kor was trained on latin input; Hangul tokenises to nothing.
                sentence = romanize(sentence)
            inputs = tokenizer(sentence, return_tensors="pt")
            inputs = {k: v.to(device) for k, v in inputs.items()}
            waveform = model(**inputs).waveform.detach().cpu().numpy().squeeze().astype(np.float32)
            chunks.append(waveform)
            chunks.append(gap)

    audio = np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)
    peak = float(np.abs(audio).max()) if audio.size else 0.0
    if peak > 0:
        # Normalise to a comfortable -1 dBFS so quiet voices are audible.
        audio = audio / peak * 0.89
    return {
        "audio": _pcm_to_wav(audio, sample_rate),
        "sample_rate": sample_rate,
        "duration": round(len(audio) / float(sample_rate), 2),
        "engine": "mms",
        "device": device,
        "voice": "mms-%s" % kind,
    }


def _synthesize_melo(text: str, language: str = "ko") -> Dict[str, Any]:
    """Native Korean / Japanese through the vendored MeloTTS models (44.1 kHz)."""
    import numpy as np

    if not melo_ready(language):
        raise TtsUnavailable(
            "The MeloTTS %s voice is not installed (models/melo-%s + models/bert-*)."
            % (language, language)
        )
    speaker = MELO_SPEAKERS.get(language, 0)
    engine = _melo_engine()
    path = os.path.join(tempfile.gettempdir(), "tts_melo_%d.wav" % os.getpid())
    try:
        engine.synthesize(text, path, speaker=speaker, language=language)
        with wave.open(path, "rb") as handle:
            sample_rate = handle.getframerate()
            width = handle.getsampwidth()
            channels = handle.getnchannels()
            data = handle.readframes(handle.getnframes())
    finally:
        if os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass

    if width != 2:
        raise TtsUnavailable("Unexpected %d-byte sample width from MeloTTS." % width)
    audio = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)
    peak = float(np.abs(audio).max()) if audio.size else 0.0
    if peak > 0:
        audio = audio / peak * 0.89
    return {
        "audio": _pcm_to_wav(audio, sample_rate),
        "sample_rate": sample_rate,
        "duration": round(len(audio) / float(sample_rate or 1), 2),
        "engine": "melo",
        "device": engine.device_name(language),
        "voice": "melo-%s-s%d" % (language, speaker),
    }


def _synthesize_coqui(text: str) -> Dict[str, Any]:
    """Uyghur through the resident Coqui worker; it hands back +10 semitones.

    The worker owns the male VITS checkpoint in .venv-coqui and paints it up to a
    female register before returning, so the pitch work stays off the main
    process and out of the request thread.
    """
    import json
    import urllib.error
    import urllib.request

    info = coqui_ug_info()
    if not info.get("ready"):
        raise TtsUnavailable(
            "The Uyghur voice worker is not running (%s). Start it with "
            "scripts\\start-coqui.vbs, or set TTS_UG_ENGINE=mms to fall back to MMS."
            % (info.get("error") or "no answer")
        )
    payload = json.dumps({"text": text}).encode("utf-8")
    request = urllib.request.Request(
        COQUI_UG_URL + "/speak",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            audio = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "ignore").strip()
        raise TtsUnavailable("Uyghur worker rejected the text: %s" % detail)
    except Exception as exc:  # noqa: BLE001
        raise TtsUnavailable("Uyghur worker unreachable: %s" % exc)

    with wave.open(io.BytesIO(audio), "rb") as handle:
        sample_rate = handle.getframerate()
        duration = handle.getnframes() / float(sample_rate or 1)
    pitch = info.get("pitch")
    return {
        "audio": audio,
        "sample_rate": sample_rate,
        "duration": round(duration, 2),
        "engine": "coqui",
        "device": "cpu",
        "voice": "coqui-ug-female" + ("+%s" % pitch if pitch is not None else ""),
    }


def _import_piper():
    """Return (PiperVoice, SynthesisConfig) from whichever package name is installed."""
    try:
        from piper_tts import PiperVoice
        from piper_tts.config import SynthesisConfig
    except ImportError:
        from piper import PiperVoice
        from piper.config import SynthesisConfig
    return PiperVoice, SynthesisConfig


def _load_piper(language: str = "kk") -> Dict[str, Any]:
    """Load one Piper ONNX once; it lives on CPU and needs no torch."""
    kind = "piper-%s" % language
    with _lock:
        cached = _cache.get(kind)
        if cached:
            return cached
        if kind in _loading:
            raise TtsUnavailable(
                "The %s voice is still loading, try again in a few seconds." % language
            )
        _loading.add(kind)
    try:
        PiperVoice, SynthesisConfig = _import_piper()
        spec = _piper_spec(language)
        onnx, config = _piper_paths(language)
        if not (os.path.isfile(onnx) and os.path.isfile(config)):
            raise TtsUnavailable(
                "Piper weights for '%s' not found in %s (need %s and its .json)."
                % (language, spec["dir"], os.path.basename(onnx))
            )
        voice = PiperVoice.load(onnx, config_path=config)
        config_obj = getattr(voice, "config", None)
        audio_obj = getattr(config_obj, "audio", None)
        sample_rate = int(
            getattr(config_obj, "sample_rate", 0)
            or getattr(audio_obj, "sample_rate", 0)
            or 0
        )
        record = {
            "voice": voice,
            "syn_config": SynthesisConfig,
            "sample_rate": sample_rate or 22050,
            "speaker": int(spec["speaker"]),
            "device": "cpu",
        }
        with _lock:
            _cache[kind] = record
        return record
    except TtsUnavailable:
        raise
    except Exception as exc:
        raise TtsUnavailable("Could not load the Piper '%s' voice: %s" % (language, exc))
    finally:
        with _lock:
            _loading.discard(kind)


def _synthesize_piper(text: str, language: str = "kk") -> Dict[str, Any]:
    import numpy as np

    record = _load_piper(language)
    voice = record["voice"]
    synth_config = record["syn_config"](speaker_id=record["speaker"])
    sample_rate = int(record["sample_rate"])

    chunks = []
    for sentence in _split(text):
        encoded = io.BytesIO()
        with wave.open(encoded, "wb") as handle:
            voice.synthesize_wav(sentence, handle, syn_config=synth_config)
        encoded.seek(0)
        with wave.open(encoded, "rb") as handle:
            rate = handle.getframerate()
            width = handle.getsampwidth()
            data = handle.readframes(handle.getnframes())
        if width != 2:
            raise TtsUnavailable("Unexpected %d-byte sample width from Piper." % width)
        sample_rate = rate
        chunks.append(np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0)
        chunks.append(np.zeros(int(rate * 0.12), dtype=np.float32))

    audio = np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)
    peak = float(np.abs(audio).max()) if audio.size else 0.0
    if peak > 0:
        audio = audio / peak * 0.89
    return {
        "audio": _pcm_to_wav(audio, sample_rate),
        "sample_rate": sample_rate,
        "duration": round(len(audio) / float(sample_rate or 1), 2),
        "engine": "piper",
        "device": "cpu",
        "voice": "piper-%s-s%d" % (language, record["speaker"]),
    }


_SAPI_SCRIPT = r"""Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
try { $synth.SelectVoice("%(voice)s") } catch { }
$synth.SetOutputToWaveFile("%(out)s")
$synth.Speak([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String("%(b64)s")))
$synth.Dispose()
"""


def _synthesize_sapi(text: str, lang: str) -> Dict[str, Any]:
    if not _sapi_available():
        raise TtsUnavailable(
            "The %s voice uses Windows SAPI, which is only available on Windows." % lang
        )
    path = os.path.join(tempfile.gettempdir(), "tts_%s_%d.wav" % (lang, os.getpid()))
    encoded = base64.b64encode(text.encode("utf-8")).decode("ascii")
    script = _SAPI_SCRIPT % {
        "voice": _sapi_voice_for(lang),
        "out": path.replace("\\", "\\\\"),
        "b64": encoded,
    }
    try:
        done = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            timeout=180,
        )
        if not os.path.exists(path):
            detail = (done.stderr or b"").decode("utf-8", "replace").strip()
            raise TtsUnavailable("SAPI produced no audio. %s" % (detail or "unknown error"))
        with open(path, "rb") as handle:
            audio = handle.read()
    finally:
        if os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass

    with wave.open(io.BytesIO(audio), "rb") as handle:
        sample_rate = handle.getframerate()
        duration = handle.getnframes() / float(sample_rate or 1)
    return {
        "audio": audio,
        "sample_rate": sample_rate,
        "duration": round(duration, 2),
        "engine": "sapi",
        "device": "cpu",
        "voice": _sapi_voice_for(lang) or "system default",
    }


def synthesize(text: str, language: Optional[str], voice: Optional[str] = None) -> Dict[str, Any]:
    """Return {"audio": wav bytes, "sample_rate", "duration", "engine", "voice"}.

    ``voice="clone"`` re-renders the result through the resident RVC worker so it
    comes out in the trained user timbre; every other value keeps the stock voice.
    """
    clean = (text or "").strip()
    if not clean:
        raise ValueError("Nothing to speak.")
    backend, key = resolve(language)
    if backend == "melo":
        result = _synthesize_melo(clean, key)
        result["language"] = key
    elif backend == "coqui":
        result = _synthesize_coqui(clean)
        result["language"] = "ug"
    elif backend == "piper":
        # key is the Piper voice id (kk / zh / en), not an MMS folder name.
        result = _synthesize_piper(clean, key)
        result["language"] = key
    elif backend == "mms":
        result = _synthesize_mms(key, clean)
        result["language"] = _mms_language_label(key)
    else:
        result = _synthesize_sapi(clean, key)
        result["language"] = key

    if str(voice or "").strip().lower() in CLONE_TRIGGERS:
        lang = result["language"]
        if lang not in CLONE_LANGS:
            # Be explicit rather than silently handing back the wrong thing:
            # the caller still gets audio, just not the trained timbre.
            result["clone_error"] = (
                "No trained timbre covers '%s'. The clone model was trained on Uyghur "
                "and Kazakh only; speaking it anyway produces the raspy artefact, so "
                "the stock voice is used instead." % lang
            )
            result["clone_ok"] = False
            result["clone_skipped"] = lang
        else:
            try:
                cloned, elapsed = _apply_voice_clone(
                    result["audio"], lang, _clone_pitch(lang, result["engine"])
                )
            except TtsUnavailable as exc:
                # The trained timbre is the default, but a stopped worker must never
                # break playback: fall back to the stock voice and flag it.
                result["clone_error"] = str(exc)
                result["clone_ok"] = False
            else:
                with wave.open(io.BytesIO(cloned), "rb") as handle:
                    sample_rate = handle.getframerate()
                    duration = handle.getnframes() / float(sample_rate or 1)
                result.update(
                    audio=cloned,
                    sample_rate=sample_rate,
                    duration=round(duration, 2),
                    engine="%s+%s" % (result["engine"], _clone_engine_name()),
                    voice="user-clone",
                    clone_ms=elapsed,
                    clone_ok=True,
                )

    result["chars"] = len(clean)
    return result


def _mms_language_label(kind: str) -> str:
    """MMS folder kind ("uig", "kaz", "mms-rus") -> the label used in headers.

    The clone path keys off this, so Uyghur and Kazakh must keep their short
    codes; everything else reports its ISO code.
    """
    if kind == "uig":
        return "ug"
    if kind == "kaz":
        return "kk"
    suffix = kind[4:] if kind.startswith("mms-") else kind
    for iso, code in MMS_ISO.items():
        if code == suffix:
            return iso
    return suffix


def _clone_pitch(language: str, engine: str) -> int:
    """Semitones the RVC worker should shift for this source/engine pair."""
    if language == "kk" and str(engine).startswith("piper"):
        return clone_pitch_kk_piper()
    return CLONE_PITCH.get(language, 0)


_CLONE_ENGINE_CACHE = {"name": None}


def _clone_engine_name() -> str:
    """Whatever engine the worker actually runs ("rvc" or "seedvc").

    The response header has to match reality: "piper+seedvc" and "piper+rvc" are
    different sounding pipelines and the caller may be A/B testing them.
    """
    if _CLONE_ENGINE_CACHE["name"]:
        return _CLONE_ENGINE_CACHE["name"]
    import json
    import urllib.request

    fallback = (os.getenv("VOICE_ENGINE", "rvc") or "rvc").strip().lower()
    try:
        with urllib.request.urlopen(VOICE_WORKER_URL + "/health", timeout=3) as response:
            payload = json.loads(response.read().decode("utf-8"))
        name = str(payload.get("engine") or fallback).strip().lower()
    except Exception:
        name = fallback
    _CLONE_ENGINE_CACHE["name"] = name
    return name


def _apply_voice_clone(audio: bytes, language: str, pitch: Optional[int] = None) -> Tuple[bytes, int]:
    """Hand a WAV to the resident worker and read back the converted take."""
    import json
    import urllib.error
    import urllib.request

    if pitch is None:
        pitch = CLONE_PITCH.get(language, 0)
    workdir = tempfile.mkdtemp(prefix="clone_")
    src = os.path.join(workdir, "in.wav")
    dst = os.path.join(workdir, "out.wav")
    try:
        with open(src, "wb") as handle:
            handle.write(audio)
        payload = json.dumps({"src": src, "dst": dst, "pitch": pitch}).encode("utf-8")
        request = urllib.request.Request(
            VOICE_WORKER_URL + "/convert",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise TtsUnavailable(
                "Voice clone service is not answering on %s (%s). Start it with "
                "scripts/start-voice.vbs, then retry." % (VOICE_WORKER_URL, exc)
            )
        if not body.get("ok") or not os.path.isfile(dst):
            raise TtsUnavailable(
                "Voice clone failed: %s" % (body.get("error") or "unknown error")
            )
        with open(dst, "rb") as handle:
            return handle.read(), int(body.get("ms", 0))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


_clone_cache: Dict[str, Any] = {"at": 0.0, "ok": False}


def clone_available(ttl: float = 5.0) -> bool:
    """Cheap probe used by the UI to decide whether to offer the toggle."""
    import json
    import time
    import urllib.request

    now = time.time()
    if now - float(_clone_cache.get("at", 0.0)) < ttl:
        return bool(_clone_cache.get("ok"))
    ok = False
    try:
        with urllib.request.urlopen(VOICE_WORKER_URL + "/health", timeout=2) as response:
            ok = bool(json.loads(response.read().decode("utf-8")).get("ready"))
    except Exception:
        ok = False
    _clone_cache.update(at=now, ok=ok)
    return ok


def status() -> Dict[str, Any]:
    # Uyghur first (its own engine), then every language Piper / MMS / MeloTTS /
    # the installed Windows voices can speak.
    languages = (
        ["ug"]
        + piper_languages()
        + mms_languages()
        + melo_languages()
        + sapi_languages()
    )
    installed = {}
    for kind in ("uig", "kaz"):
        installed["mms_tts_%s" % kind] = os.path.isdir(_model_dir(kind))
    for kind in mms_languages():
        installed["mms_%s" % kind] = True
    for lang in piper_languages():
        installed["piper_%s" % lang] = True
    installed["sapi"] = _sapi_available()
    installed["melo_ko"] = melo_ready("ko")
    installed["melo_ja"] = melo_ready("ja")
    coqui = coqui_ug_info()
    installed["coqui_ug"] = bool(coqui.get("ready"))
    loaded = sorted(_cache.keys())
    return {
        "tts_available": any(installed.values()),
        "tts_device": _device_preference(),
        "tts_languages": sorted({code for code in languages if _has_voice(code)}),
        "tts_loaded": loaded,
        "tts_engine_state": installed,
        "kaz_engine": kaz_engine(),
        "piper_languages": piper_languages(),
        "mms_languages": mms_languages(),
        "melo_languages": melo_languages(),
        "melo_ko_speaker": MELO_KO_SPEAKER,
        "melo_ja_speaker": MELO_JA_SPEAKER,
        "coqui_ug": coqui,
        "sapi_languages": sapi_languages(),
        "piper_kk_speaker": PIPER_KK_SPEAKER,
        "piper_zh_speaker": _piper_spec("zh")["speaker"],
        "piper_en_speaker": _piper_spec("en")["speaker"],
        "voice_clone": clone_available(),
        "voice_clone_url": VOICE_WORKER_URL,
        "voice_clone_engine": _clone_engine_name(),
    }


def _has_voice(code: str) -> bool:
    try:
        backend, key = resolve(code)
    except UnsupportedTtsLanguage:
        return False
    if backend == "sapi":
        return _sapi_available()
    if backend == "piper":
        return piper_ready(key)
    if backend == "melo":
        return melo_ready(key)
    if backend == "coqui":
        return coqui_ready()
    return os.path.isdir(_model_dir(key))
