"""Estimate the median f0 of rendered samples, to tell male from female voices.

Autocorrelation over voiced frames only; the threshold is 165 Hz (a male voice
rarely sustains above it, a female voice rarely sits below).
"""

import glob
import os
import sys
import wave

import numpy as np


def read_wav(path):
    with wave.open(path, "rb") as handle:
        rate = handle.getframerate()
        width = handle.getsampwidth()
        channels = handle.getnchannels()
        frames = handle.readframes(handle.getnframes())
    if width == 2:
        data = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    elif width == 4:
        data = np.frombuffer(frames, dtype=np.float32).copy()
    elif width == 3:
        raw = np.frombuffer(frames, dtype=np.uint8).reshape(-1, 3)
        wide = np.zeros((raw.shape[0], 4), dtype=np.uint8)
        wide[:, :3] = raw
        wide[:, 3] = raw[:, 2]
        merged = wide.view(np.int32).reshape(-1)
        data = (merged >> 8).astype(np.float32) / 8388608.0
    else:
        raise SystemExit("unsupported sample width %d: %s" % (width, path))
    if channels > 1:
        data = data.reshape(-1, channels).mean(axis=1)
    return data, rate


def median_f0(path, fmin=70.0, fmax=400.0):
    signal, rate = read_wav(path)
    window = int(rate * 0.04)
    hop = int(rate * 0.02)
    lo = int(rate / fmax)
    hi = int(rate / fmin)
    values = []
    for start in range(0, max(1, len(signal) - window), hop):
        frame = signal[start:start + window]
        if frame.size < window:
            break
        frame = frame - frame.mean()
        energy = float(np.sqrt((frame ** 2).mean()))
        if energy < 0.01:
            continue
        corr = np.correlate(frame, frame, mode="full")[window - 1:]
        if corr[0] <= 0:
            continue
        corr = corr / corr[0]
        span = corr[lo:hi]
        if span.size == 0:
            continue
        peak = int(np.argmax(span)) + lo
        if corr[peak] < 0.3:
            continue
        values.append(rate / peak)
    if not values:
        return None
    return float(np.median(values))


def main():
    folder = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        "docs", "voice-tuning", "multilang")
    for path in sorted(glob.glob(os.path.join(folder, "*.wav"))):
        value = median_f0(path)
        name = os.path.basename(path)
        if value is None:
            print("%-18s  n/a" % name)
            continue
        guess = "female" if value >= 165 else "male"
        print("%-18s  %6.1f Hz  %s" % (name, value, guess))


if __name__ == "__main__":
    main()
