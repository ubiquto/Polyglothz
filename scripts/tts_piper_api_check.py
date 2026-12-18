"""Hit the live /speak endpoint and record headers plus a wav for listening."""
import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY = ""
with open(os.path.join(ROOT, ".env"), "r", encoding="utf-8") as fh:
    for line in fh:
        if line.startswith("API_SECRET_KEY="):
            KEY = line.split("=", 1)[1].strip()

CASES = [
    ("kk_short", "kk", "\u0411\u04af\u0433\u0456\u043d \u043c\u0435\u043d \u0431\u0456\u0440 \u0442\u0430\u0431\u0430\u049b \u043f\u0430\u043b\u0430\u0443 \u0436\u04d9\u043d\u0435 \u0431\u0435\u0441 \u0441\u0430\u043c\u0441\u0430 \u0436\u0435\u0434\u0456\u043c."),
    ("kk_long", "kk", "\u0411\u04af\u0433\u0456\u043d \u0430\u0443\u0430 \u0440\u0430\u0439\u044b \u0430\u0448\u044b\u049b \u0431\u043e\u043b\u0434\u044b. \u0421\u0430\u0493\u0430\u0442 \u0442\u04af\u0441\u043a\u0435 \u0431\u0456\u0437 \u049b\u0430\u043b\u0430 \u043e\u0440\u0442\u0430\u043b\u044b\u0493\u044b\u043d\u0430 \u0431\u0430\u0440\u0430\u043c\u044b\u0437. \u0416\u043e\u043b\u0434\u0430 \u0434\u04af\u043a\u0435\u043d\u0434\u0435\u0440\u0434\u0435\u043d \u043d\u0430\u043d \u043c\u0435\u043d \u0436\u0435\u043c\u0456\u0441 \u0441\u0430\u0442\u044b\u043f \u0430\u043b\u0430\u043c\u044b\u0437."),
    ("kk_stock", "kk", "\u0411\u04af\u0433\u0456\u043d \u043c\u0435\u043d \u0431\u0456\u0440 \u0442\u0430\u0431\u0430\u049b \u043f\u0430\u043b\u0430\u0443 \u0436\u04d9\u043d\u0435 \u0431\u0435\u0441 \u0441\u0430\u043c\u0441\u0430 \u0436\u0435\u0434\u0456\u043c."),
]
OUT = os.path.join(ROOT, "docs", "voice-tuning", "piper-final")
os.makedirs(OUT, exist_ok=True)

for name, lang, text in CASES:
    voice = None if name.endswith("stock") else "clone"
    body = json.dumps({"text": text, "language": lang, "voice": voice}).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:8000/speak", data=body,
        headers={"Content-Type": "application/json", "X-API-Key": KEY}, method="POST",
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        audio = resp.read()
        headers = dict(resp.headers)
    path = os.path.join(OUT, name + ".wav")
    with open(path, "wb") as fh:
        fh.write(audio)
    print("%-9s %s engine=%s voice=%s dur=%s clone_ok=%s skipped=%s clone_ms=%s bytes=%d"
          % (name, lang, headers.get("x-tts-engine"), headers.get("x-tts-voice"),
             headers.get("x-tts-duration"), headers.get("x-tts-clone-ok"),
             headers.get("x-tts-clone-skipped") or "-", headers.get("x-tts-clone-ms"),
             len(audio)))
