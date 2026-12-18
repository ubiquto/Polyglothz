"""Render one text three ways for an A/B listening test.

  1. Piper raw (uncloned)
  2. RVC clone (current shipped path, via the 8011 worker)
  3. Seed-VC clone (offline, run separately by the caller)

Usage: python scripts/tts_gen_ab.py <tag>
Writes docs/voice-tuning/ab/<tag>_raw.wav and <tag>_rvc.wav
"""
import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "voice-tuning", "ab")

# Three short Kazakh sentences, no ASCII quoting issues.
TEXT = "\u0411\u04af\u0433\u0456\u043d \u0430\u0443\u0430 \u0440\u0430\u0439\u044b \u0436\u0430\u049b\u0441\u044b, \u043a\u04af\u043d \u0430\u0448\u044b\u049b. \u0411\u0456\u0437 \u0442\u0430\u04a3\u0435\u0440\u0442\u0435\u04a3 \u0436\u04af\u0440\u0456\u043f, \u0441\u0430\u044f\u0445\u0430\u0442\u0442\u0430\u0443\u0434\u044b \u0436\u043e\u0441\u043f\u0430\u0440\u043b\u0430\u0434\u044b\u049b. \u0411\u04b1\u043b \u0436\u043e\u043b \u04b1\u0437\u0430\u049b \u0431\u043e\u043b\u0441\u0430 \u0434\u0430, \u043a\u0435\u0437\u0434\u0435\u0441\u0443\u043b\u0435\u0440 \u043a\u04e9\u043f \u0431\u043e\u043b\u0430\u0434\u044b."


def piper_raw(dst):
    sys.path.insert(0, ROOT)
    from api import tts

    if not tts.piper_ready():
        raise SystemExit("piper not ready")
    audio = tts._synthesize_piper(TEXT)["audio"]
    with open(dst, "wb") as fh:
        fh.write(audio)
    return dst


def rvc_clone(src, dst, pitch=3):
    body = json.dumps({"src": src, "dst": dst, "pitch": pitch}).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:8011/convert", data=body, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=600) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main():
    tag = sys.argv[1] if len(sys.argv) > 1 else "long"
    os.makedirs(OUT, exist_ok=True)
    raw = os.path.join(OUT, tag + "_raw.wav")
    piper_raw(raw)
    print("raw ok", os.path.getsize(raw))
    res = rvc_clone(raw, os.path.join(OUT, tag + "_rvc.wav"))
    print("rvc ok", res.get("ms"), "ms")


if __name__ == "__main__":
    main()
