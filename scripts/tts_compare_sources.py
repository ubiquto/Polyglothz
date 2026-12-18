"""Compare the two Kazakh sources sentence by sentence, with and without the clone.

Averaging over several sentences is the only honest way to compare: Piper's
stochastic duration predictor changes the length of every render, and a single
3 s metric window then lands on different phonemes.

Usage: python scripts/tts_compare_sources.py
"""
import importlib
import json
import os
import sys
import urllib.request
import wave

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "docs", "voice-tuning", "source-compare")
WORKER = os.getenv("VOICE_WORKER_URL", "http://127.0.0.1:8011").rstrip("/")

SENTENCES = [
    "\u0411\u04af\u0433\u0456\u043d \u0430\u0443\u0430 \u0440\u0430\u0439\u044b \u0430\u0448\u044b\u049b \u0431\u043e\u043b\u0434\u044b.",
    "\u041c\u0435\u043d \u043a\u0456\u0442\u0430\u043f \u043e\u049b\u044b\u0493\u0430\u043d\u0434\u044b \u04b1\u043d\u0430\u0442\u0430\u043c\u044b\u043d.",
    "\u0411\u0456\u0437 \u0435\u0440\u0442\u0435\u04a3 \u049b\u0430\u043b\u0430\u0493\u0430 \u0431\u0430\u0440\u0430\u043c\u044b\u0437.",
    "\u0411\u04af\u0433\u0456\u043d \u043c\u0435\u043d \u0431\u0456\u0440 \u0442\u0430\u0431\u0430\u049b \u043f\u0430\u043b\u0430\u0443 \u0436\u04d9\u043d\u0435 \u0431\u0435\u0441 \u0441\u0430\u043c\u0441\u0430 \u0436\u0435\u0434\u0456\u043c.",
    "\u041e\u043b \u043c\u0435\u043a\u0442\u0435\u043f\u0442\u0435 \u0430\u0493\u044b\u043b\u0448\u044b\u043d \u0442\u0456\u043b\u0456\u043d \u04af\u0439\u0440\u0435\u043d\u0435\u0434\u0456.",
]


def load_wav(path):
    with wave.open(path, "rb") as h:
        sr = h.getframerate()
        sw = h.getsampwidth()
        raw = h.readframes(h.getnframes())
    if sw == 2:
        x = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
    else:
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, sw)
        v = b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16)
        v = np.where(v >= 1 << 23, v - (1 << 24), v)
        x = v.astype(np.float64) / float(1 << 23)
    return x, sr


def metrics(x, sr):
    win, hop = 1024, 512
    if len(x) < win:
        return {}
    frames = 1 + (len(x) - win) // hop
    w = np.hanning(win)
    spec = np.empty((frames, win // 2 + 1))
    for i in range(frames):
        spec[i] = np.abs(np.fft.rfft(x[i * hop:i * hop + win] * w))
    freqs = np.fft.rfftfreq(win, 1.0 / sr)
    pw = spec ** 2
    tot = pw.sum() + 1e-18
    out = {}
    for lo, hi in ((0, 300), (300, 1000), (1000, 4000), (4000, 7000), (7000, 11000)):
        m = (freqs >= lo) & (freqs < hi)
        out["%d-%dk" % (lo // 1000, hi // 1000)] = float(pw[:, m].sum() / tot * 100)
    seg = x[: min(len(x), sr * 3)]
    ac = np.correlate(seg, seg, mode="full")[len(seg) - 1:]
    lo_i, hi_i = int(sr / 400), int(sr / 70)
    out["hnr"] = float(ac[lo_i:hi_i].max() / (ac[0] + 1e-18)) if hi_i > lo_i else 0.0
    return out


def clone(src, dst):
    body = json.dumps({"src": src, "dst": dst}).encode("utf-8")
    req = urllib.request.Request(WORKER + "/convert", data=body,
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=300) as resp:
        return json.loads(resp.read().decode("utf-8"))


def run_engine(engine):
    os.environ["TTS_KAZ_ENGINE"] = engine
    import api.tts as tts
    importlib.reload(tts)
    rows = {"raw": [], "clone": []}
    tag = engine
    for i, text in enumerate(SENTENCES):
        result = tts.synthesize(text, "kk", None)
        raw_path = os.path.join(OUT, "%s_%d_raw.wav" % (tag, i))
        with open(raw_path, "wb") as fh:
            fh.write(result["audio"])
        x, sr = load_wav(raw_path)
        rows["raw"].append(metrics(x, sr))

        try:
            clone(raw_path, os.path.join(OUT, "%s_%d_clone.wav" % (tag, i)))
            cx, csr = load_wav(os.path.join(OUT, "%s_%d_clone.wav" % (tag, i)))
            rows["clone"].append(metrics(cx, csr))
        except Exception as exc:  # noqa: BLE001
            print("  clone failed on sentence %d: %s" % (i, exc))
    return rows


def summarise(rows):
    keys = ["hnr", "0-0k", "0-1k", "1-4k", "4-7k", "7-11k"]
    out = {}
    for stage, items in rows.items():
        if not items:
            continue
        out[stage] = {k: float(np.mean([m.get(k, 0.0) for m in items])) for k in keys}
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    report = {}
    for engine in ("mms", "piper"):
        rows = run_engine(engine)
        report[engine] = summarise(rows)
    lines = []
    for engine in ("mms", "piper"):
        for stage in ("raw", "clone"):
            data = report[engine].get(stage, {})
            if not data:
                continue
            lines.append(
                "%-5s %-5s hnr=%.3f  0-300=%4.1f%%  300-1k=%4.1f%%  1-4k=%4.1f%%  4-7k=%4.1f%%  7-11k=%4.1f%%"
                % (engine, stage, data["hnr"], data["0-0k"], data["0-1k"], data["1-4k"],
                   data["4-7k"], data["7-11k"])
            )
    text = "\n".join(lines)
    with open(os.path.join(OUT, "metrics.txt"), "w", encoding="utf-8") as fh:
        fh.write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
