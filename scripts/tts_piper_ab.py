"""A/B the Piper Kazakh voice against the current MMS voice, in the user's timbre.

For every speaker of the Piper model it
  1. synthesizes the Kazakh test sentence,
  2. estimates the median F0 of the source,
  3. shifts it onto the F0 of the already approved clone render,
  4. runs the RVC worker so the result is in the user's voice,
  5. prints band metrics for the raw and the cloned file.

Usage: python scripts/tts_piper_ab.py [tag]
"""
import io
import json
import os
import sys
import urllib.request
import wave

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(ROOT, "models", "piper-kk")
ONNX = os.path.join(MODEL_DIR, "kk_KZ-issai-high.onnx")
CFG = os.path.join(MODEL_DIR, "kk_KZ-issai-high.onnx.json")
WORKER = os.getenv("VOICE_WORKER_URL", "http://127.0.0.1:8011").rstrip("/")
TAG = sys.argv[1] if len(sys.argv) > 1 else "piper"
OUT = os.path.join(ROOT, "docs", "voice-tuning", TAG)
REFERENCE = os.path.join(ROOT, "docs", "voice-tuning", "v4", "kk.wav")
if not os.path.exists(REFERENCE):
    # The v4 baseline is not committed (A/B clips are regenerated locally);
    # fall back to the Seed-VC reference clip that does ship.
    REFERENCE = os.path.join(ROOT, "docs", "voice-tuning", "seedvc", "ref_user.wav")

TEXT = "\u0411\u04af\u0433\u0456\u043d \u043c\u0435\u043d \u0431\u0456\u0440 \u0442\u0430\u0431\u0430\u049b \u043f\u0430\u043b\u0430\u0443 \u0436\u04d9\u043d\u0435 \u0431\u0435\u0441 \u0441\u0430\u043c\u0441\u0430 \u0436\u0435\u0434\u0456\u043c."


def read_wav(path):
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


def write_wav(path, x, sr):
    with wave.open(path, "wb") as h:
        h.setnchannels(1)
        h.setsampwidth(2)
        h.setframerate(sr)
        h.writeframes((np.clip(x, -1.0, 1.0) * 32767).astype(np.int16).tobytes())


def bands(x, sr):
    win, hop = 1024, 256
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
    for lo, hi in ((0, 300), (300, 1000), (1000, 4000), (4000, 7000)):
        m = (freqs >= lo) & (freqs < hi)
        out["%d-%dk" % (lo // 1000, hi // 1000)] = round(float(pw[:, m].sum() / tot * 100), 1)
    seg = x[: min(len(x), sr * 3)]
    ac = np.correlate(seg, seg, mode="full")[len(seg) - 1:]
    lo_i, hi_i = int(sr / 400), int(sr / 70)
    out["hnr"] = round(float(ac[lo_i:hi_i].max() / (ac[0] + 1e-18)), 3) if hi_i > lo_i else 0
    return out


def median_f0(x, sr):
    win, hop = 1024, 256
    lo_i, hi_i = int(sr / 400), int(sr / 70)
    vals = []
    for i in range(0, max(1, len(x) - win), hop):
        seg = x[i:i + win]
        if np.sqrt((seg ** 2).mean()) < 0.01:
            continue
        ac = np.correlate(seg, seg, mode="full")[len(seg) - 1:]
        if hi_i >= len(ac):
            continue
        lag = lo_i + int(np.argmax(ac[lo_i:hi_i]))
        if ac[lag] > 0.3 * ac[0]:
            vals.append(sr / float(lag))
    return float(np.median(vals)) if vals else 0.0


def synth(voice, text, sid):
    from piper_tts.config import SynthesisConfig

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        voice.synthesize_wav(text, wav, syn_config=SynthesisConfig(speaker_id=sid))
    buf.seek(0)
    with wave.open(buf, "rb") as wav:
        sr = wav.getframerate()
        raw = wav.readframes(wav.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0, sr


def clone(src, dst, pitch):
    body = json.dumps({"src": src, "dst": dst, "pitch": pitch}).encode("utf-8")
    req = urllib.request.Request(WORKER + "/convert", data=body,
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=300) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main():
    from piper_tts import PiperVoice

    os.makedirs(OUT, exist_ok=True)
    target_f0 = 0.0
    if os.path.isfile(REFERENCE):
        ref, ref_sr = read_wav(REFERENCE)
        target_f0 = median_f0(ref, ref_sr)
    print("reference f0: %.1f Hz" % target_f0)

    voice = PiperVoice.load(ONNX, config_path=CFG)
    lines = []
    for sid in range(6):
        x, sr = synth(voice, TEXT, sid)
        raw_path = os.path.join(OUT, "kk_piper_sid%d.wav" % sid)
        write_wav(raw_path, x, sr)
        f0 = median_f0(x, sr)
        shift = 0
        if target_f0 > 0 and f0 > 0:
            shift = int(round(12.0 * np.log2(target_f0 / f0)))
            shift = max(-12, min(12, shift))
        dst = os.path.join(OUT, "kk_piper_sid%d_clone.wav" % sid)
        try:
            clone(raw_path, dst, shift)
            cx, csr = read_wav(dst)
            cb = bands(cx, csr)
            ok = "ok"
        except Exception as exc:  # noqa: BLE001
            cb = {}
            ok = "clone-failed:%s" % type(exc).__name__
        rb = bands(x, sr)
        lines.append(
            "sid=%d f0=%.0fHz shift=%+d clone=%s | raw hnr=%s %s | clone hnr=%s %s"
            % (sid, f0, shift, ok, rb.get("hnr"),
               " ".join("%s:%.1f%%" % kv for kv in rb.items() if kv[0] != "hnr"),
               cb.get("hnr"),
               " ".join("%s:%.1f%%" % kv for kv in cb.items() if kv[0] != "hnr"))
        )
    text = "\n".join(lines)
    with open(os.path.join(OUT, "metrics.txt"), "w", encoding="utf-8") as fh:
        fh.write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
