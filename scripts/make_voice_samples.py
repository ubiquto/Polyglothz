# -*- coding: utf-8 -*-
"""Render the four listening samples for a given tag (used while tuning)."""
import json
import os
import sys
import urllib.request

import numpy as np
import wave

ROOT = r"E:\AAAGithubsource\Translator"
TAG = sys.argv[1] if len(sys.argv) > 1 else "v3"
OUT = os.path.join(ROOT, "docs", "voice-tuning", TAG)
os.makedirs(OUT, exist_ok=True)

with open(os.path.join(ROOT, ".env"), "r", encoding="utf-8") as fh:
    KEY = ""
    for line in fh:
        if line.startswith("API_SECRET_KEY="):
            KEY = line.split("=", 1)[1].strip()

CASES = [
    ("ug", "بۈگۈن مەن بىر قاچا پولۇ ۋە بەش سامسا يېدىم."),
    ("kk", "Бүгін мен бір табақ палау және бес самса жедім."),
]


def bands(path):
    with wave.open(path, "rb") as h:
        sr = h.getframerate()
        sw = h.getsampwidth()
        raw = h.readframes(h.getnframes())
    b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, sw)
    if sw == 2:
        x = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
    else:
        v = b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16)
        v = np.where(v >= 1 << 23, v - (1 << 24), v)
        x = v.astype(np.float64) / float(1 << 23)
    win, hop = 1024, 256
    frames = 1 + (len(x) - win) // hop
    w = np.hanning(win)
    spec = np.empty((frames, win // 2 + 1))
    for i in range(frames):
        spec[i] = np.abs(np.fft.rfft(x[i * hop:i * hop + win] * w))
    freqs = np.fft.rfftfreq(win, 1.0 / sr)
    pw = spec ** 2
    tot = pw.sum() + 1e-18
    out = {}
    for lo, hi in ((0, 300), (300, 1000), (1000, 4000), (4000, 7000), (7000, 11000), (11000, 20000)):
        m = (freqs >= lo) & (freqs < hi)
        out["%d-%dk" % (lo // 1000, hi // 1000)] = round(float(pw[:, m].sum() / tot * 100), 1)
    seg = x[: min(len(x), sr * 3)]
    ac = np.correlate(seg, seg, mode="full")[len(seg) - 1:]
    lo, hi = int(sr / 400), int(sr / 70)
    out["hnr"] = round(float(ac[lo:hi].max() / (ac[0] + 1e-18)), 3) if hi > lo else 0
    return out


lines = []
for lang, text in CASES:
    body = json.dumps({"text": text, "language": lang, "voice": "clone"}).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:8000/speak", data=body,
        headers={"Content-Type": "application/json", "X-API-Key": KEY}, method="POST",
    )
    with urllib.request.urlopen(req, timeout=240) as resp:
        audio = resp.read()
        h = resp.headers
    path = os.path.join(OUT, "%s.wav" % lang)
    with open(path, "wb") as fh:
        fh.write(audio)
    b = bands(path)
    lines.append(
        "%-3s clone_ok=%s ms=%-5s hnr=%-5s %s"
        % (lang, h.get("x-tts-clone-ok"), h.get("x-tts-clone-ms"), b.pop("hnr"),
           " ".join("%s:%.1f%%" % kv for kv in b.items()))
    )

with open(os.path.join(OUT, "metrics.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines))
print("\n".join(lines))
