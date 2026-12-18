"""Call /speak once per language and save the wav, so the API path is verified.

The direct api.tts check proves the engine; this proves the HTTP path the web UI
and the phone client will actually use, including the response headers.
"""

import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

KEY = ""
with open(os.path.join(ROOT, ".env"), "r", encoding="utf-8") as handle:
    for line in handle:
        if line.strip().startswith("API_SECRET_KEY="):
            KEY = line.split("=", 1)[1].strip()
            break

BASE = "http://127.0.0.1:8000"
CASES = [
    ("zh", "\u8fd9\u4e2a\u7ffb\u8bd1\u5668\u73b0\u5728\u7528\u7684\u662f\u79bb\u7ebf\u4e2d\u6587\u53d1\u97f3\u3002"),
    ("en", "This sentence is spoken by the offline English voice."),
    ("kk", "\u0411\u04af\u0433\u0456\u043d \u0430\u0443\u0430 \u0440\u0430\u0439\u044b \u0435\u043a\u0435\u043d."),
    ("ug", "\u0628\u06c7\u06af\u06c8\u0646 \u0647\u0627\u06cb\u0627 \u064a\u0627\u062e\u0634\u0649."),
]

outdir = os.path.join(ROOT, "docs", "voice-tuning", "multilang")
os.makedirs(outdir, exist_ok=True)

for lang, text in CASES:
    body = json.dumps({"text": text, "language": lang}).encode("utf-8")
    request = urllib.request.Request(
        BASE + "/speak",
        data=body,
        headers={"Content-Type": "application/json", "X-API-Key": KEY},
    )
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            audio = response.read()
            headers = {k.lower(): v for k, v in response.headers.items()}
    except Exception as exc:
        detail = ""
        if hasattr(exc, "read"):
            detail = exc.read().decode("utf-8", "replace")[:300]
        print("%-3s FAILED %s %s" % (lang, exc, detail))
        continue
    path = os.path.join(outdir, "api_%s.wav" % lang)
    with open(path, "wb") as handle:
        handle.write(audio)
    print("%-3s %6d bytes  engine=%-14s clone=%s" % (
        lang, len(audio), headers.get("x-tts-engine", "?"),
        headers.get("x-clone-skipped", "-")))
