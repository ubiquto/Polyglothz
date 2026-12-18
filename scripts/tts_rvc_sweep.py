"""Sweep RVC knobs on one fixed source and score each variant.

The source is held constant (a raw Piper render), so any change in the
metrics is caused by the clone stage alone.

Usage: python scripts/tts_rvc_sweep.py [source.wav] [pitch]
Output: docs/voice-tuning/rvc-sweep/<tag>.wav + metrics.txt
"""
import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from tts_rasp_diag import analyse  # noqa: E402

SRC = os.path.join(ROOT, "docs", "voice-tuning", "piper-final", "kk_stock.wav")
OUT = os.path.join(ROOT, "docs", "voice-tuning", "rvc-sweep")
API = "http://127.0.0.1:8011/convert"

# tag: (index_rate, protect, eq)
VARIANTS = [
    ("s0_eq0", (0.00, 0.33, 0)),
    ("s0_eq1", (0.00, 0.33, 1)),
    ("s0_p50_eq1", (0.00, 0.50, 1)),
    ("s30_p50_eq1", (0.30, 0.50, 1)),
    ("s50_eq1", (0.50, 0.33, 1)),
    ("base_s30_eq1", (0.30, 0.33, 1)),
]


def post(src, dst, pitch, index, protect, eq):
    body = json.dumps(
        {
            "src": src,
            "dst": dst,
            "pitch": pitch,
            "index": index,
            "protect": protect,
            "eq": eq,
        }
    ).encode("utf-8")
    req = urllib.request.Request(API, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else SRC
    pitch = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    if not os.path.isfile(src):
        raise SystemExit("missing source: %s" % src)
    os.makedirs(OUT, exist_ok=True)
    lines = ["source: %s  pitch: %+d" % (os.path.basename(src), pitch), ""]
    base = analyse(src)
    lines.append(
        "%-16s snr=%5.1f 1-2k=%.3f 2-4k=%.3f 4-8k=%.3f (raw source reference)"
        % ("SOURCE", base["snr_db"], base["1-2k"]["flat"], base["2-4k"]["flat"], base["4-8k"]["flat"])
    )
    for tag, (idx, prot, eq) in VARIANTS:
        dst = os.path.join(OUT, tag + ".wav")
        try:
            res = post(src, dst, pitch, idx, prot, eq)
        except Exception as exc:
            lines.append("%-16s ERROR %s" % (tag, exc))
            continue
        d = analyse(dst)
        lines.append(
            "%-16s snr=%5.1f 1-2k=%.3f 2-4k=%.3f 4-8k=%.3f jit1-2k=%.2f  %dms"
            % (
                tag,
                d["snr_db"],
                d["1-2k"]["flat"],
                d["2-4k"]["flat"],
                d["4-8k"]["flat"],
                d["1-2k"]["jitter"],
                res.get("ms", 0),
            )
        )
    text = "\n".join(lines) + "\n"
    with open(os.path.join(OUT, "metrics.txt"), "w", encoding="utf-8") as fh:
        fh.write(text)
    print(text)


if __name__ == "__main__":
    main()
