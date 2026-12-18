"""Resident Uyghur voice worker (Coqui VITS, raised to a female register).

Runs from the dedicated .venv-coqui because coqui-tts pins its own torch and
transformers build. The main service talks to it over HTTP on 127.0.0.1:8012.

    POST /speak   {"text": "..."}  -> audio/wav
    GET  /health                   -> {"ready": true, ...}
"""

import io
import json
import os
import sys
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np
import soundfile as sf

HOST = "127.0.0.1"
PORT = int(os.getenv("COQUI_UG_PORT", "8012"))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(ROOT, "models", "coqui-ug")
MODEL_PATH = os.path.join(MODEL_DIR, "best_model.pth")
CONFIG_PATH = os.path.join(MODEL_DIR, "config.json")
PITCH = int(os.getenv("COQUI_UG_PITCH", "10"))

STATE = {"model": None, "error": None, "loaded_at": None, "count": 0}
LOCK = threading.Lock()


def load_model():
    from TTS.api import TTS

    started = time.time()
    tts = TTS(model_path=MODEL_PATH, config_path=CONFIG_PATH, progress_bar=False)
    STATE["model"] = tts
    STATE["loaded_at"] = time.time() - started
    print("coqui loaded in %.1fs" % STATE["loaded_at"], flush=True)


def pcm_to_wav(audio, sample_rate):
    audio = np.asarray(audio, dtype=np.float32)
    peak = float(np.abs(audio).max()) if audio.size else 0.0
    if peak > 0:
        audio = audio / peak * 0.89
    pcm = np.clip(audio * 32767.0, -32768, 32767).astype(np.int16)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(int(sample_rate))
        handle.writeframes(pcm.tobytes())
    return buffer.getvalue()


def synthesize(text):
    if STATE["model"] is None:
        raise RuntimeError("model not loaded")
    import librosa

    tmp = os.path.join(
        os.environ.get("TEMP", ROOT), "coqui_ug_%d.wav" % threading.get_ident()
    )
    with LOCK:
        STATE["model"].tts_to_file(text=text, file_path=tmp)
    try:
        data, sr = sf.read(tmp)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    if data.ndim > 1:
        data = data.mean(axis=1)
    if PITCH:
        data = librosa.effects.pitch_shift(
            y=np.asarray(data, dtype=np.float32), sr=sr, n_steps=PITCH
        )
    STATE["count"] += 1
    return pcm_to_wav(data, sr), int(sr)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.split("?")[0] != "/health":
            self._send(404, b"not found", "text/plain")
            return
        payload = {
            "ready": STATE["model"] is not None,
            "engine": "coqui-ug-female",
            "pitch": PITCH,
            "load_seconds": round(STATE["loaded_at"] or 0, 1),
            "requests": STATE["count"],
            "error": STATE["error"],
        }
        self._send(200, json.dumps(payload).encode("utf-8"), "application/json")

    def do_POST(self):
        if self.path.split("?")[0] != "/speak":
            self._send(404, b"not found", "text/plain")
            return
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        try:
            text = json.loads(raw.decode("utf-8")).get("text") or ""
        except Exception:
            self._send(400, b"bad json", "text/plain")
            return
        text = text.strip()
        if not text:
            self._send(400, b"empty text", "text/plain")
            return
        try:
            audio, sr = synthesize(text)
        except Exception as exc:  # noqa: BLE001 - surface the reason to the caller
            self._send(500, str(exc).encode("utf-8"), "text/plain")
            return
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(len(audio)))
        self.send_header("X-Sample-Rate", str(sr))
        self.end_headers()
        self.wfile.write(audio)


def main():
    if not (os.path.isfile(MODEL_PATH) and os.path.isfile(CONFIG_PATH)):
        print("missing weights: %s" % MODEL_PATH, flush=True)
        return 1
    try:
        load_model()
    except Exception as exc:  # noqa: BLE001
        STATE["error"] = "%s: %s" % (type(exc).__name__, exc)
        print("load failed %s" % STATE["error"], flush=True)
        return 1
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print("listening on %s:%d pitch=%d" % (HOST, PORT, PITCH), flush=True)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
