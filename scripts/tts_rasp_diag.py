"""Locate the rasp: compare the raw Piper render with its cloned twin.

Rasp has two different signatures and they need different fixes:
  * source rasp   -> the raw render already carries it (band flatness high,
                     noise floor present in silence)
  * clone rasp    -> the raw render is clean, the RVC output grows a steady
                     hiss / jitter, usually in 2-8 kHz

Usage: python scripts/tts_rasp_diag.py [file ...]
"""
import os
import sys
import wave

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT = [
    os.path.join(ROOT, "docs", "voice-tuning", "piper-final", "kk_stock.wav"),
    os.path.join(ROOT, "docs", "voice-tuning", "piper-final", "kk_short.wav"),
    os.path.join(ROOT, "docs", "voice-tuning", "v4", "kk.wav"),
]


def load(path):
    with wave.open(path, "rb") as h:
        sr, sw = h.getframerate(), h.getsampwidth()
        raw = h.readframes(h.getnframes())
    if sw == 2:
        x = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
    else:
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, sw)
        v = b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16)
        v = np.where(v >= 1 << 23, v - (1 << 24), v)
        x = v.astype(np.float64) / float(1 << 23)
    return x, sr


def frame_spec(x, win=1024, hop=256):
    n = 1 + max(0, (len(x) - win) // hop)
    w = np.hanning(win)
    out = np.empty((n, win // 2 + 1))
    for i in range(n):
        out[i] = np.abs(np.fft.rfft(x[i * hop:i * hop + win] * w))
    return out


def analyse(path):
    x, sr = load(path)
    spec = frame_spec(x)
    freqs = np.fft.rfftfreq(1024, 1.0 / sr)
    rms = np.sqrt((spec ** 2).mean(axis=1)) + 1e-12
    loud = rms > np.percentile(rms, 70)

    def band(lo, hi, sel):
        m = (freqs >= lo) & (freqs < hi)
        return spec[sel][:, m]

    info = {"path": os.path.basename(path), "sr": sr, "dur": len(x) / float(sr)}
    # Steady noise: median of the quietest 20% of frames, relative to speech level.
    quiet = rms < np.percentile(rms, 20)
    info["quiet_rms"] = float(np.median(rms[quiet]))
    info["speech_rms"] = float(np.median(rms[loud]))
    info["snr_db"] = round(20 * np.log10(info["speech_rms"] / max(info["quiet_rms"], 1e-12)), 1)

    for name, (lo, hi) in {"1-2k": (1000, 2000), "2-4k": (2000, 4000),
                           "4-8k": (4000, 8000), "8-11k": (8000, 11000)}.items():
        if hi > sr / 2:
            continue
        b = band(lo, hi, loud)
        if b.size == 0:
            continue
        # Spectral flatness: 1.0 is white noise, near 0 is a clean tone.
        flat = np.exp(np.mean(np.log(b + 1e-12), axis=1)) / (np.mean(b, axis=1) + 1e-12)
        # Frame to frame magnitude jitter: rasp shows up as unstable harmonics.
        jitter = float(np.mean(np.abs(np.diff(np.log(b.mean(axis=1) + 1e-12)))))
        info[name] = {"flat": round(float(np.median(flat)), 4), "jitter": round(jitter, 3)}
    return info


def main():
    paths = sys.argv[1:] or DEFAULT
    for p in paths:
        if not os.path.isfile(p):
            print("missing", p)
            continue
        d = analyse(p)
        print("%-14s sr=%5d dur=%5.2fs snr=%5.1fdB  " % (d["path"], d["sr"], d["dur"], d["snr_db"]), end="")
        print("  ".join("%s flat=%.3f jit=%.2f" % (k, v["flat"], v["jitter"])
                        for k, v in d.items() if isinstance(v, dict)))


if __name__ == "__main__":
    main()
