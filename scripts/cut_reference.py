"""Cut a clean 20 s reference clip for zero-shot cloning (ASCII only)."""
import os
import sys
import wave

import numpy as np

SRC = sys.argv[1]
DST = sys.argv[2]
START = float(sys.argv[3]) if len(sys.argv) > 3 else 60.0
LEN = float(sys.argv[4]) if len(sys.argv) > 4 else 20.0

with wave.open(SRC, "rb") as h:
    sr, ch, sw, n = h.getframerate(), h.getnchannels(), h.getsampwidth(), h.getnframes()
    h.setpos(int(START * sr))
    raw = h.readframes(int(LEN * sr))

if sw == 2:
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
else:
    b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, sw)
    v = b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16)
    v = np.where(v >= 1 << 23, v - (1 << 24), v)
    x = v.astype(np.float64) / float(1 << 23)

if ch > 1:
    x = x.reshape(-1, ch).mean(axis=1)

rms = float(np.sqrt((x ** 2).mean()) + 1e-12)
x = x * 10 ** ((-20.0 - 20 * np.log10(rms)) / 20)
peak = float(np.abs(x).max())
if peak > 0.9:
    x = x / peak * 0.9

os.makedirs(os.path.dirname(os.path.abspath(DST)), exist_ok=True)
with wave.open(DST, "wb") as h:
    h.setnchannels(1)
    h.setsampwidth(2)
    h.setframerate(sr)
    h.writeframes((x * 32767).astype(np.int16).tobytes())

print("wrote %s  sr=%d  dur=%.2fs" % (DST, sr, len(x) / float(sr)))
