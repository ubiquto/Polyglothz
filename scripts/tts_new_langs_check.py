"""Verify the new MMS languages through the real /speak endpoint.

Same path the web UI and the phone client use, including the headers, so a
working engine and a working HTTP route are both proven.

  python scripts/tts_new_langs_check.py
"""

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

BASE = "http://127.0.0.1:8000"
CASES = [
    ("ru", "\u0417\u0434\u0440\u0430\u0432\u0441\u0442\u0432\u0443\u0439\u0442\u0435. \u042d\u0442\u043e \u043f\u0440\u043e\u0432\u0435\u0440\u043a\u0430 \u0440\u0443\u0441\u0441\u043a\u043e\u0433\u043e \u0433\u043e\u043b\u043e\u0441\u0430."),
    ("ko", "\uc548\ub155\ud558\uc138\uc694. \ud55c\uad6d\uc5b4 \ubaa9\uc18c\uac00 \uc815\uc0c1 \uc791\ub3d9\ud569\ub2c8\ub2e4."),
    ("th", "\u0e2a\u0e27\u0e31\u0e2a\u0e14\u0e35\u0e04\u0e23\u0e31\u0e1a \u0e19\u0e35\u0e48\u0e04\u0e37\u0e2d\u0e01\u0e32\u0e23\u0e17\u0e14\u0e2a\u0e2d\u0e1a\u0e40\u0e2a\u0e35\u0e22\u0e07\u0e20\u0e32\u0e29\u0e32\u0e44\u0e17\u0e22"),
    ("tr", "Merhaba. Bu bir T\u00fcrk\u00e7e ses testidir."),
    ("pl", "Dzie\u0144 dobry. To jest test polskiego g\u0142osu."),
    ("vi", "Xin ch\u00e0o. \u0110\u00e2y l\u00e0 b\u00e0i ki\u1ec3m tra gi\u1ecdng n\u00f3i ti\u1ebfng Vi\u1ec7t."),
    ("km", "\u1787\u17c6\u179a\u17b6\u1799\u1791\u17c4\u1793 \u1793\u17c1\u17c7\u1787\u17b6\u1780\u17b6\u179a\u179f\u17c5\u179b\u17c1\u1784\u179f\u17b9\u17c6\u179f\u17b6\u1799\u1797\u17b6\u179f\u17b6\u1781\u17d2\u1798\u17c2\u179a"),
    ("sw", "Habari. Hii ni jaribio la sauti ya Kiswahili."),
    ("ha", "Sannu. Wannan gwajin muryar Hausa ne."),
    ("am", "\u1230\u120b\u121d \u12e8\u1206\u1295\u1295 \u12e8\u12f0\u1295\u1260\u122d \u121d\u1235\u121b\u122d \u1290\u12cd"),
]

outdir = os.path.join(ROOT, "docs", "voice-tuning", "multilang")
os.makedirs(outdir, exist_ok=True)

rows = []
for lang, text in CASES:
    body = json.dumps({"text": text, "language": lang}).encode("utf-8")
    request = urllib.request.Request(
        BASE + "/speak",
        data=body,
        headers={"Content-Type": "application/json", "X-API-Key": KEY},
    )
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            audio = response.read()
            headers = {k.lower(): v for k, v in response.headers.items()}
    except Exception as exc:
        detail = ""
        if hasattr(exc, "read"):
            detail = exc.read().decode("utf-8", "replace")[:200]
        print("%-3s FAILED %s %s" % (lang, exc, detail), flush=True)
        rows.append({"language": lang, "ok": False, "detail": str(exc)})
        continue
    path = os.path.join(outdir, "api_%s.wav" % lang)
    with open(path, "wb") as handle:
        handle.write(audio)
    print("%-3s %7d bytes  engine=%-10s rate=%s" % (
        lang, len(audio), headers.get("x-tts-engine", "?"),
        headers.get("x-tts-sample-rate", "?")), flush=True)
    rows.append({"language": lang, "ok": True, "bytes": len(audio),
                 "engine": headers.get("x-tts-engine")})

with open(os.path.join(ROOT, "docs", "tts-new-langs.json"), "w", encoding="utf-8") as handle:
    json.dump(rows, handle, ensure_ascii=False, indent=2)
