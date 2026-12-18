"""Smoke test the Kazakh Piper path inside api.tts, with and without the clone."""
import os
import sys
import time
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from api import tts  # noqa: E402

TEXT = "\u0411\u04af\u0433\u0456\u043d \u043c\u0435\u043d \u0431\u0456\u0440 \u0442\u0430\u0431\u0430\u049b \u043f\u0430\u043b\u0430\u0443 \u0436\u04d9\u043d\u0435 \u0431\u0435\u0441 \u0441\u0430\u043c\u0441\u0430 \u0436\u0435\u0434\u0456\u043c."
OUT = os.path.join(ROOT, "docs", "voice-tuning", "piper")

print("piper_ready:", tts.piper_ready())
print("kaz_engine:", tts.kaz_engine())
print("resolve kk:", tts.resolve("kk"))
print("status kaz:", tts.status().get("kaz_engine"), tts.status().get("tts_engine_state"))

os.makedirs(OUT, exist_ok=True)
for voice in ("", "clone"):
    started = time.time()
    result = tts.synthesize(TEXT, "kk", voice or None)
    elapsed = int((time.time() - started) * 1000)
    name = "api_kk_%s.wav" % (voice or "stock")
    path = os.path.join(OUT, name)
    with open(path, "wb") as fh:
        fh.write(result["audio"])
    with wave.open(path, "rb") as h:
        sr = h.getframerate()
        frames = h.getnframes()
    print("%-6s engine=%-10s voice=%-14s sr=%d dur=%.2fs ms=%d clone_ok=%s err=%s"
          % (voice or "stock", result.get("engine"), result.get("voice"), sr,
             frames / float(sr or 1), elapsed, result.get("clone_ok"),
             (result.get("clone_error") or "")[:80]))
