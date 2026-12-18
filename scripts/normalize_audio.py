"""Match a wav to the app's output spec: 48 kHz, -18 dBFS RMS, no EQ.

Usage: python scripts/normalize_audio.py <src> <dst> [target_rms_db]
"""
import os
import sys
import wave

import numpy as np

SRC, DST = sys.argv[1], sys.argv[2]
TARGET = float(sys.argv[3]) if len(sys.argv) > 3 else -18.0


def load(path):
    with wave.open(path, "rb") as h:
        sr, sw = h.getframerate(), h.getsampwidth()
        n = h.getnframes()
        raw = h.readframes(n)
    if sw == 2:
        x = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
    else:
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, sw)
        v = b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16)
        v = np.where(v >= 1 << 23, v - (1 << 24), v)
        x = v.astype(np.float64) / float(1 << 23)
    return x, sr


def resample(x, sr, dst_sr):
    if sr == dst_sr:
        return x
    n_out = int(round(len(x) * dst_sr / float(sr)))
    t_out = np.arange(n_out) / float(dst_sr)
    t_in = np.arange(len(x)) / float(sr)
    return np.interp(t_out, t_in, x)


x, sr = load(SRC)
x = resample(x, sr, 48000)
rms = float(np.sqrt((x ** 2).mean()) + 1e-12)
x = x * 10 ** ((TARGET - 20 * np.log10(rms)) / 20)
peak = float(np.abs(x).max())
if peak > 0.92:
    x = x / peak * 0.92

os.makedirs(os.path.dirname(os.path.abspath(DST)), exist_ok=True)
with wave.open(DST, "wb") as h:
    h.setnchannels(1)
    h.setsampwidth(2)
    h.setframerate(48000)
    h.writeframes((x * 32767).astype(np.int16).tobytes())
print("wrote %s dur=%.2fs rms=%.1fdB peak=%.2f" % (DST, len(x) / 48000.0, TARGET, float(np.abs(x).max())))
