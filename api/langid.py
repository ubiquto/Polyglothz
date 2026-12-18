"""Character-class language guesser.

No model, no network: it counts how many characters of the input fall into each
Unicode script block, then refines the answer for the two ambiguous cases —
Latin-script languages (separated by diacritics) and Arabic-script languages
(separated by the letters only Uyghur uses).

The output is a (NLLB code, confidence) pair. Confidence is the winning share of
non-space characters, not a calibrated probability, and callers only use it as a
tie-breaker and for Google's ``isReliable`` flag.
"""

from typing import Tuple

try:  # package import (uvicorn api.main:app)
    from .langs import (
        DEFAULT_CODE,
        LATIN_HINTS,
        SCRIPT_TO_CODE,
        UYGHUR_MARKERS,
    )
except ImportError:  # script import (uvicorn main:app from inside api/)
    from langs import (  # type: ignore
        DEFAULT_CODE,
        LATIN_HINTS,
        SCRIPT_TO_CODE,
        UYGHUR_MARKERS,
    )

# Block table, in evaluation order. First matching row wins, so the ranges must
# stay disjoint; ``None`` means "count it, no script claim yet".
_BLOCKS = (
    ("Latin", 0x0041, 0x007A),
    ("Latin", 0x00C0, 0x024F),
    ("Devanagari", 0x0900, 0x097F),
    ("Bengali", 0x0980, 0x09FF),
    ("Arabic", 0x0600, 0x06FF),
    ("Arabic", 0x0750, 0x077F),
    ("Cyrillic", 0x0400, 0x04FF),
    ("Han", 0x4E00, 0x9FFF),
    ("Kana", 0x3040, 0x30FF),
    ("Hangul", 0xAC00, 0xD7A3),
    ("Thai", 0x0E00, 0x0E7F),
    ("Greek", 0x0370, 0x03FF),
    ("Hebrew", 0x0590, 0x05FF),
    ("Tamil", 0x0B80, 0x0BFF),
    ("Telugu", 0x0C00, 0x0C7F),
    ("Kannada", 0x0C80, 0x0CFF),
    ("Malayalam", 0x0D00, 0x0D7F),
    ("Gujarati", 0x0A80, 0x0AFF),
    ("Gurmukhi", 0x0A00, 0x0A7F),
    ("Georgian", 0x10A0, 0x10FF),
    ("Armenian", 0x0530, 0x058F),
    ("Sinhala", 0x0D80, 0x0DFF),
    ("Khmer", 0x1780, 0x17FF),
    ("Lao", 0x0E80, 0x0EFF),
    ("Myanmar", 0x1000, 0x109F),
    ("Ethiopic", 0x1200, 0x137F),
    ("Oriya", 0x0B00, 0x0B7F),
)

# Insertion order fixes tie-breaking: the first script to reach the maximum wins.
_SCRIPT_ORDER = (
    "Latin", "Devanagari", "Bengali", "Arabic", "Cyrillic", "Han", "Hangul",
    "Kana", "Thai", "Greek", "Hebrew", "Tamil", "Telugu", "Kannada",
    "Malayalam", "Gujarati", "Gurmukhi", "Georgian", "Armenian", "Sinhala",
    "Khmer", "Lao", "Myanmar", "Ethiopic", "Oriya", "Other",
)

UYGHUR_MIN_SHARE = 0.05


def _script_of(codepoint: int) -> str:
    for name, low, high in _BLOCKS:
        if low <= codepoint <= high:
            return name
    return "Other"


def detect(text: str) -> Tuple[str, float]:
    """Guess the language of ``text``.

    Returns ``(NLLB code, confidence)``. Empty or whitespace-only input is
    English with zero confidence, which is what every existing caller expects.
    """
    if not text or not text.strip():
        return DEFAULT_CODE, 0.0

    counts = {name: 0 for name in _SCRIPT_ORDER}
    latin_hits = {code: 0 for code, _chars, _t in LATIN_HINTS}
    total = 0
    latin_total = 0
    uyghur_total = 0

    for char in text:
        if char.isspace():
            continue
        total += 1
        script = _script_of(ord(char))
        counts[script] += 1

        if script == "Latin":
            latin_total += 1
            for code, marks, _threshold in LATIN_HINTS:
                if char in marks:
                    latin_hits[code] += 1
        elif script == "Arabic" and char in UYGHUR_MARKERS:
            uyghur_total += 1

    if total == 0:
        return DEFAULT_CODE, 0.0

    dominant = max(_SCRIPT_ORDER, key=lambda name: counts[name])
    share = counts[dominant] / total

    if dominant == "Latin" and latin_total > 0:
        for code, _marks, threshold in LATIN_HINTS:
            hit_share = latin_hits[code] / latin_total
            if hit_share >= threshold:
                return code, hit_share
        return DEFAULT_CODE, share

    # Arabic script covers Arabic, Persian, Urdu, Pashto, Sindhi, Kurdish and
    # Uyghur. Only Uyghur uses the marker letters, so a visible share of them
    # overrides the generic Arabic answer.
    if dominant == "Arabic" and uyghur_total > 0:
        uyghur_share = uyghur_total / max(counts["Arabic"], 1)
        if uyghur_share >= UYGHUR_MIN_SHARE:
            return "uig_Arab", uyghur_share

    if dominant in SCRIPT_TO_CODE:
        return SCRIPT_TO_CODE[dominant], share

    # Digits, punctuation and symbols only: no script claim, no confidence.
    return DEFAULT_CODE, 0.0
