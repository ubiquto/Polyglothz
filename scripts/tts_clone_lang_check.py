"""Speak Kazakh and Uyghur in the trained timbre, so all four voices sit side by side."""

import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY = ""
with open(os.path.join(ROOT, ".env"), "r", encoding="utf-8") as handle:
    for line in handle:
        if line.strip().startswith("API_SECRET_KEY="):
            KEY = line.split("=", 1)[1].strip()
            break

CASES = [
    ("kk", "\u0411\u04af\u0433\u0456\u043d \u0430\u0443\u0430 \u0440\u0430\u0439\u044b \u0435\u043a\u0435\u043d, "
           "\u0441\u0435\u0439\u0456\u043b\u0435\u0443\u0433\u0435 \u0448\u044b\u049b\u0430\u0439\u044b\u049b."),
    ("ug", "\u0628\u06c7\u06af\u06c8\u0646 \u0647\u0627\u06cb\u0627 \u064a\u0627\u062e\u0634\u0649\u060c "
           "\u0628\u0627\u063a\u0686\u0649\u062f\u0627 \u0633\u06d5\u064a\u0644\u06d5 \u0642\u0649\u0644\u0627\u064a\u0644\u0649."),
]

outdir = os.path.join(ROOT, "docs", "voice-tuning", "multilang")
for lang, text in CASES:
    body = json.dumps({"text": text, "language": lang, "voice": "clone"}).encode("utf-8")
    request = urllib.request.Request(
        "http://127.0.0.1:8000/speak",
        data=body,
        headers={"Content-Type": "application/json", "X-API-Key": KEY},
    )
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            audio = response.read()
            headers = {k.lower(): v for k, v in response.headers.items()}
    except Exception as exc:
        print("%s FAILED %s" % (lang, exc))
        continue
    path = os.path.join(outdir, "api_%s_clone.wav" % lang)
    with open(path, "wb") as handle:
        handle.write(audio)
    print("%-3s %6d bytes engine=%-16s clone_ok=%s" % (
        lang, len(audio), headers.get("x-tts-engine", "?"),
        headers.get("x-clone-ok", "-")))
