"""Probe the Piper Kazakh voice: synthesize one sentence per speaker and report stats.

Usage:
    python scripts/tts_piper_probe.py [text_file] [out_dir]
"""
import io
import os
import sys
import wave

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(ROOT, "models", "piper-kk")
ONNX = os.path.join(MODEL_DIR, "kk_KZ-issai-high.onnx")
CFG = os.path.join(MODEL_DIR, "kk_KZ-issai-high.onnx.json")


def load_voice():
    try:
        from piper_tts import PiperVoice
    except ImportError:
        from piper import PiperVoice

    return PiperVoice.load(ONNX, config_path=CFG)


def synth(voice, text, speaker_id):
    try:
        from piper_tts.config import SynthesisConfig
    except ImportError:
        from piper.config import SynthesisConfig

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        voice.synthesize_wav(text, wav, syn_config=SynthesisConfig(speaker_id=speaker_id))
    buf.seek(0)
    with wave.open(buf, "rb") as wav:
        sr = wav.getframerate()
        data = wav.readframes(wav.getnframes())
    pcm = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
    return pcm, sr


def stats(pcm, sr):
    if pcm.size == 0:
        return {}
    spec = np.abs(np.fft.rfft(pcm * np.hanning(pcm.size)))
    freqs = np.fft.rfftfreq(pcm.size, 1.0 / sr)
    total = spec.sum() + 1e-9
    out = {"dur": pcm.size / sr, "rms": float(np.sqrt((pcm ** 2).mean()))}
    for lo, hi in ((0, 300), (300, 1000), (1000, 4000), (4000, 7000), (7000, 11000)):
        m = (freqs >= lo) & (freqs < hi)
        out["b%d" % lo] = float(spec[m].sum() / total * 100.0)
    return out


def main():
    text_file = sys.argv[1] if len(sys.argv) > 1 else None
    out_dir = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "docs", "voice-tuning", "piper")
    os.makedirs(out_dir, exist_ok=True)
    if text_file and os.path.exists(text_file):
        with open(text_file, "r", encoding="utf-8") as f:
            lines = [ln.strip() for ln in f if ln.strip()]
        text = lines[0]
    else:
        text = "\u0411\u04af\u0433\u0456\u043d \u0430\u0443\u0430 \u0440\u0430\u0439\u044b \u04e9\u0442\u0435 \u0436\u0430\u049b\u0441\u044b."

    voice = load_voice()
    print("loaded:", ONNX)
    print("speakers:", getattr(voice.config, "num_speakers", "?"))
    for sid in range(6):
        try:
            pcm, sr = synth(voice, text, sid)
        except Exception as exc:  # noqa: BLE001
            print("sid", sid, "FAILED", type(exc).__name__, exc)
            continue
        path = os.path.join(out_dir, "spk%d.wav" % sid)
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes((np.clip(pcm, -1, 1) * 32767).astype(np.int16).tobytes())
        s = stats(pcm, sr)
        print("sid=%d sr=%d dur=%.2fs rms=%.3f low=%.1f%% mid=%.1f%% pres=%.1f%% air=%.1f%%"
              % (sid, sr, s["dur"], s["rms"], s["b0"], s["b300"], s["b1000"], s["b4000"]))


if __name__ == "__main__":
    main()
