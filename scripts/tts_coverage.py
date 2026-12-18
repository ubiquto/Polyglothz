"""Summarise the Piper voice catalogue: which languages, best voice, download size.

Reads voices.json (fetch it first, see docs/tts.md) and prints one line per
language code, so the decision "add this language's voice?" is grounded in real
file sizes instead of guesses.
"""

import json
import os

VOICES = os.path.join(os.environ.get("TEMP", "."), "tr_voices.json")

with open(VOICES, "r", encoding="utf-8") as handle:
    catalogue = json.load(handle)

ORDER = {"high": 3, "medium": 2, "low": 1, "x_low": 0}
by_lang = {}
for name, meta in catalogue.items():
    code = ((meta.get("language") or {}).get("code") or "").lower()
    if not code:
        continue
    size = 0
    for fname, info in (meta.get("files") or {}).items():
        if fname.endswith(".onnx"):
            size = int(info.get("size_bytes") or 0)
    by_lang.setdefault(code, []).append((name, (meta.get("quality") or "").lower(), size))

rows = []
for code, voices in by_lang.items():
    voices.sort(key=lambda v: (ORDER.get(v[1], 0), v[2]), reverse=True)
    best, quality, size = voices[0]
    rows.append((code, len(voices), best, quality, size))

rows.sort(key=lambda r: r[0])
print("piper languages: %d" % len(rows))
print("%-5s %5s  %-42s %-7s %8s" % ("code", "n", "best voice", "tier", "MB"))
total = 0
for code, count, best, quality, size in rows:
    total += size
    print("%-5s %5d  %-42s %-7s %8.1f" % (code, count, best, quality, size / 1048576.0))
print("one best voice per language adds up to %.1f MB" % (total / 1048576.0))
