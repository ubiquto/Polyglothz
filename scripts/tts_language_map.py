"""Count how many of the app's languages can get a Piper voice.

The app names languages in English ("russian", "chinese_simplified"), while the
Piper catalogue keys them by ISO 639-1. This script joins the two so the coverage
numbers come from data rather than from guessing.
"""

import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOICES = os.path.join(os.environ.get("TEMP", "."), "tr_voices.json")

NAME_TO_ISO = {
    "afrikaans": "af", "albanian": "sq", "arabic": "ar", "armenian": "hy",
    "basque": "eu", "bengali": "bn", "bulgarian": "bg", "catalan": "ca",
    "chinese_simplified": "zh", "chinese_traditional": "zh", "croatian": "hr",
    "czech": "cs", "danish": "da", "dutch": "nl", "english": "en",
    "estonian": "et", "finnish": "fi", "french": "fr", "georgian": "ka",
    "german": "de", "greek": "el", "gujarati": "gu", "hebrew": "he",
    "hindi": "hi", "hungarian": "hu", "icelandic": "is", "indonesian": "id",
    "irish": "ga", "italian": "it", "japanese": "ja", "kazakh": "kk",
    "kannada": "kn",
    "korean": "ko", "latvian": "lv",
    "lithuanian": "lt", "luxembourgish": "lb", "macedonian": "mk",
    "malay": "ms", "malayalam": "ml", "marathi": "mr", "nepali": "ne",
    "norwegian": "no", "persian": "fa", "polish": "pl", "portuguese": "pt",
    "romanian": "ro", "russian": "ru", "serbian": "sr", "sinhala": "si",
    "slovak": "sk", "slovenian": "sl", "spanish": "es", "swahili": "sw",
    "swedish": "sv", "tamil": "ta", "telugu": "te", "thai": "th",
    "turkish": "tr", "ukrainian": "uk", "urdu": "ur", "uyghur": "ug",
    "uzbek": "uz", "vietnamese": "vi", "welsh": "cy",
}

KEY = ""
with open(os.path.join(ROOT, ".env"), "r", encoding="utf-8") as handle:
    for line in handle:
        if line.strip().startswith("API_SECRET_KEY="):
            KEY = line.split("=", 1)[1].strip()
            break

request = urllib.request.Request(
    "http://127.0.0.1:8000/languages", headers={"X-API-Key": KEY}
)
with urllib.request.urlopen(request, timeout=30) as response:
    payload = json.loads(response.read().decode("utf-8"))
raw = payload.get("targets") or payload.get("languages") or []
names = [x if isinstance(x, str) else (x.get("code") or x.get("language") or "") for x in raw]
names = sorted(set(n for n in names if n))

with open(VOICES, "r", encoding="utf-8") as handle:
    catalogue = json.load(handle)
piper = set()
for meta in catalogue.values():
    code = ((meta.get("language") or {}).get("code") or "").lower()
    if code:
        piper.add(code.split("_")[0])

installed = {"ug", "kk", "zh", "en"}
rows = []
for name in names:
    iso = NAME_TO_ISO.get(name, "")
    if not iso:
        continue
    rows.append((name, iso, iso in piper))

can = [r for r in rows if r[2]]
unmapped = [n for n in names if n not in NAME_TO_ISO]
print("app languages          : %d" % len(names))
print("mapped to ISO          : %d" % len(rows))
print("piper voice available  : %d" % len(can))
print("already installed      : %d" % len(installed))
print("addable (not installed): %d" % (len(can) - len(installed)))
print("no piper voice         : %d" % (len(names) - len(can)))
print("")
print("addable:", ", ".join(r[0] for r in can if r[1] not in installed))
print("")
print("unmapped names:", ", ".join(unmapped))
