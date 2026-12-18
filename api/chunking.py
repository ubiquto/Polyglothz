"""Sentence-aware text chunking.

Why this exists
---------------
NLLB translates inside a ~1024 token context and the decoder is capped. The
original code fed whole paragraphs in and silently returned a truncated
translation. Splitting on sentence boundaries keeps every request inside the
model's comfort zone.

It is also the piece the future speech front end reuses: an ASR pass emits one
segment per utterance, and each segment goes through the same translate path.
"""
import re

# Split *after* sentence terminators (lookbehind keeps the punctuation attached),
# after whitespace following latin terminators, and on hard line breaks.
_SENTENCE_BOUNDARY = re.compile(r"(?<=[。！？；…])|(?<=[.!?])\s+|\n+")
_CJK = re.compile(r"[\u3000-\u303f\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uff00-\uffef]")


def split_sentences(text: str, max_chars: int = 400) -> list:
    """Split ``text`` into chunks no longer than ``max_chars`` characters.

    Short sentences are merged back together while they still fit, so we do not
    pay one model call per comma. A single oversized sentence is hard-split.
    """
    if max_chars <= 0:
        max_chars = 400
    text = (text or "").strip()
    if not text:
        return []

    chunks: list = []
    buf = ""
    for part in _SENTENCE_BOUNDARY.split(text):
        part = (part or "").strip()
        if not part:
            continue

        if len(part) > max_chars:
            if buf:
                chunks.append(buf)
                buf = ""
            chunks.extend(_hard_split(part, max_chars))
            continue

        if not buf:
            buf = part
        elif len(buf) + 1 + len(part) <= max_chars:
            joiner = "" if _is_cjk(buf[-1]) or _is_cjk(part[0]) else " "
            buf = buf + joiner + part
        else:
            chunks.append(buf)
            buf = part

    if buf:
        chunks.append(buf)
    return chunks


def _hard_split(part: str, max_chars: int) -> list:
    return [part[i:i + max_chars] for i in range(0, len(part), max_chars)]


def _is_cjk(char: str) -> bool:
    return bool(_CJK.match(char))
