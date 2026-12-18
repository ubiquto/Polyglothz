"""Speak one sentence per language and report which engine actually answered.

Run this after dropping a Piper voice into models/piper-<lang> to confirm the
whole chain (resolve -> synth -> wav) before touching the service.
"""

import os
import sys
import wave
import io

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from api import tts  # noqa: E402

SAMPLES = {
    "zh": "\u4eca\u5929\u7684\u5929\u6c14\u5f88\u597d\uff0c\u6211\u4eec\u53bb\u516c\u56ed\u6563\u6b65\u5427\u3002",
    "en": "The weather is lovely today, so let us take a walk in the park.",
    "kk": "\u0411\u04af\u0433\u0456\u043d \u0430\u0443\u0430 \u0440\u0430\u0439\u044b \u0435\u043a\u0435\u043d, \u0441\u0435\u0439\u0456\u043b\u0435\u0443\u0433\u0435 \u0448\u044b\u049b\u0430\u0439\u044b\u049b.",
}

outdir = os.path.join(ROOT, "docs", "voice-tuning", "multilang")
os.makedirs(outdir, exist_ok=True)

for lang, text in SAMPLES.items():
    try:
        backend, key = tts.resolve(lang)
        result = tts.synthesize(text, lang)
        path = os.path.join(outdir, "%s_%s.wav" % (lang, result.get("engine", "?")))
        with open(path, "wb") as handle:
            handle.write(result["audio"])
        with wave.open(io.BytesIO(result["audio"]), "rb") as handle:
            frames = handle.getnframes()
            rate = handle.getframerate()
        print("%-3s backend=%-6s key=%-4s engine=%-6s voice=%-18s %5.2fs @%d Hz  %s"
              % (lang, backend, key, result.get("engine"), result.get("voice"),
                 frames / float(rate or 1), rate, os.path.basename(path)))
    except Exception as exc:
        print("%-3s FAILED: %s" % (lang, exc))

print("status:", tts.status()["tts_engine_state"])
