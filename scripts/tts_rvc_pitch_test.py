"""Does the pitch shift itself create the rasp?

Same source, index rate fixed at 0, EQ off, only f0_up_key changes.
Usage: python scripts/tts_rvc_pitch_test.py
"""
import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from tts_rasp_diag import analyse  # noqa: E402

SRC = os.path.join(ROOT, "docs", "voice-tuning", "piper-final", "kk_stock.wav")
OUT = os.path.join(ROOT, "docs", "voice-tuning", "rvc-pitch")
API = "http://127.0.0.1:8011/convert"
PITCHES = [-2, 0, 2, 3, 6]


def post(src, dst, pitch):
    body = json.dumps({"src": src, "dst": dst, "pitch": pitch, "index": 0.0, "eq": 0}).encode("utf-8")
    req = urllib.request.Request(API, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main():
    os.makedirs(OUT, exist_ok=True)
    lines = []
    for p in PITCHES:
        dst = os.path.join(OUT, "p%+d.wav" % p)
        try:
            post(SRC, dst, p)
        except Exception as exc:
            lines.append("pitch %+d ERROR %s" % (p, exc))
            continue
        d = analyse(dst)
        lines.append(
            "pitch %+d  snr=%5.1f  1-2k=%.3f  2-4k=%.3f  4-8k=%.3f  jit=%.2f"
            % (p, d["snr_db"], d["1-2k"]["flat"], d["2-4k"]["flat"], d["4-8k"]["flat"], d["1-2k"]["jitter"])
        )
    text = "\n".join(lines) + "\n"
    with open(os.path.join(OUT, "metrics.txt"), "w", encoding="utf-8") as fh:
        fh.write(text)
    print(text)


if __name__ == "__main__":
    main()
