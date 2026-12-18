"""Measure the Korean MMS voice pitch and render pitch-shifted variants.

Run with the RVC venv (it is the only one with librosa/soundfile). ASCII only.
"""
import os
import sys

import librosa
import numpy as np
import soundfile as sf

ROOT = r"E:\AAAGithubsource\Translator"
SRC = os.path.join(ROOT, "docs", "voice-tuning", "multilang", "api_ko2.wav")
OUT_DIR = os.path.join(ROOT, "docs", "voice-tuning", "multilang")

y, sr = librosa.load(SRC, sr=None, mono=True)
f0 = librosa.yin(y, fmin=60, fmax=400, sr=sr, frame_length=2048)
voiced = f0[(f0 > 60) & (f0 < 400)]
median = float(np.median(voiced))
low = float(np.percentile(voiced, 20))
high = float(np.percentile(voiced, 80))
print("sample_rate=%d duration=%.2fs median_f0=%.1fHz p20=%.1f p80=%.1f"
      % (sr, len(y) / float(sr), median, low, high))

for steps in (2, 3, 4, 5):
    shifted = librosa.effects.pitch_shift(y, sr=sr, n_steps=float(steps))
    path = os.path.join(OUT_DIR, "api_ko2_fem%d.wav" % steps)
    sf.write(path, shifted, sr)
    print("wrote %s (+%d semitones)" % (os.path.basename(path), steps))
