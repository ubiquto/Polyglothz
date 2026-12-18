# -*- coding: utf-8 -*-
"""Resident RVC voice service for the offline translator.

Loads the trained voice once, then converts any WAV posted to it. Runs on the
RVC virtualenv because it needs torch, librosa, soundfile and faiss.

Endpoints (127.0.0.1, port from VOICE_PORT, default 8011):
    GET  /health            -> {"ready": bool, "model": str, "error": str|null}
    POST /convert           -> {"src": abs path, "dst": abs path, "pitch": int}
                               returns {"ok": true, "dst": path, "ms": int}

The output is resampled to 48 kHz and RMS-normalised to -18 dBFS, matching the
preview renders the user already approved.
"""
import json
import os
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_dotenv(path):
    """Read KEY=VALUE pairs from .env without adding a dependency.

    start-service.vbs launches this file straight from python.exe, so the
    process inherits no project environment. Without this loader every VOICE_*
    setting in .env is silently ignored and the code defaults win.
    """
    if not os.path.isfile(path):
        return
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            for line in handle:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                if not key:
                    continue
                os.environ.setdefault(key, value.strip().strip('"').strip("'"))
    except OSError:
        pass


_load_dotenv(os.path.join(ROOT, ".env"))

RVC_ROOT = os.environ.get(
    "RVC_ROOT", r"E:\VioceStudio\rvc\Retrieval-based-Voice-Conversion-WebUI"
)
FFDIR = os.environ.get(
    "RVC_FFDIR",
    r"E:\VioceStudio\runningenvir\VoiceStudio\data\media_tools\ffbin-df95abcb0ce6\win32",
)

os.environ["PATH"] = FFDIR + ";" + os.environ.get("PATH", "")
os.environ["PYTHONIOENCODING"] = "utf-8"
os.environ["RVC_CUDA_GRAPH"] = "0"
os.environ.pop("PYTHONPATH", None)
sys.path.insert(0, RVC_ROOT)

MODEL = os.environ.get("VOICE_MODEL", "user_ugkk.pth")
PORT = int(os.environ.get("VOICE_PORT", "8011"))
# Which timbre engine answers /convert. "rvc" is the trained model (fast, 48 kHz,
# but its 200-epoch decoder adds roughness); "seedvc" is zero-shot conversion
# from a 20 s reference (cleaner, 22.05 kHz, ~10x slower). The two never coexist:
# together they do not fit in 8 GB of VRAM.
ENGINE = (os.environ.get("VOICE_ENGINE", "rvc") or "rvc").strip().lower()
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def _rooted(value, fallback):
    """Resolve a possibly relative path against the project root, not the CWD."""
    value = (value or fallback).strip() or fallback
    return value if os.path.isabs(value) else os.path.join(ROOT, value)


SEEDVC_ROOT = _rooted(os.environ.get("VOICE_SEEDVC_ROOT"), r"third_party\seed-vc-main")
SEEDVC_REF = _rooted(os.environ.get("VOICE_SEEDVC_REF"), r"docs\voice-tuning\seedvc\ref_user.wav")
SEEDVC_CKPT = os.environ.get(
    "VOICE_SEEDVC_CHECKPOINT", r"checkpoints\DiT_seed_v2_uvit_whisper_small_wavenet_bigvgan_pruned.pth"
)
SEEDVC_CONFIG = os.environ.get(
    "VOICE_SEEDVC_CONFIG", r"configs\presets\config_dit_mel_seed_uvit_whisper_small_wavenet.yml"
)
SEEDVC_STEPS = int(os.environ.get("VOICE_SEEDVC_STEPS", "30"))
SEEDVC_CFG = float(os.environ.get("VOICE_SEEDVC_CFG", "0.7"))
# Retrieval blend. 0.5 pulled too much of the 16 kHz MMS source back in through
# the index, which is heard as rasp; 0.35 keeps the timbre without the grain.
INDEX_RATE = float(os.environ.get("VOICE_INDEX_RATE", "0.30"))
# protect=0.5 preserved too many of the source's noisy voiceless frames.
PROTECT = float(os.environ.get("VOICE_PROTECT", "0.33"))
RMS_MIX = float(os.environ.get("VOICE_RMS_MIX", "0"))
TARGET_RMS = float(os.environ.get("VOICE_TARGET_RMS", "-18"))
# Corrective EQ after conversion: the 40 kHz model trained on 24 kHz material
# piles energy below 400 Hz and starves 2-8 kHz, which reads as muffled.
# "Thin out the body, lift the presence, add air" is the shape that fixed the
# dullness complaints.
EQ_ENABLE = os.environ.get("VOICE_EQ", "1").strip() not in {"0", "off", "false"}
EQ_RUMBLE_HZ = float(os.environ.get("VOICE_EQ_RUMBLE_HZ", "100"))
EQ_BODY_DB = float(os.environ.get("VOICE_EQ_BODY_DB", "-6"))
EQ_LOWMID_DB = float(os.environ.get("VOICE_EQ_LOWMID_DB", "-3.5"))
EQ_PRESENCE_DB = float(os.environ.get("VOICE_EQ_PRESENCE_DB", "10"))
EQ_AIR_DB = float(os.environ.get("VOICE_EQ_AIR_DB", "3.5"))
EQ_LOWPASS_HZ = float(os.environ.get("VOICE_EQ_LOWPASS_HZ", "12000"))
# rmvpe measured no worse than pm/crepe on this material, so it stays the
# default; per-request override is still available via {"f0": "pm"}.
F0_METHOD = os.environ.get("VOICE_F0_METHOD", "rmvpe").strip() or "rmvpe"

_state = {
    "vc": None,
    "index": None,
    "speaker": 0,
    "ready": False,
    "error": None,
    "device": None,
    "model": None,
    "calls": 0,
}
_lock = threading.Lock()


def log(msg):
    sys.stderr.write("[voice-worker] %s\n" % msg)
    sys.stderr.flush()


def load_engine():
    if ENGINE == "seedvc":
        return load_seedvc()

    import infer.cli as rvc
    from infer.vc.modules import VC

    model_path = rvc.resolve_model(MODEL)
    os.environ["weight_root"] = str(model_path.parent)
    name = model_path.name
    count, speakers = rvc.load_model_metadata(model_path)
    speaker = rvc.select_speaker(count, speakers, None)
    index = rvc.resolve_index(None, name, speaker, INDEX_RATE)

    config = rvc.create_config()
    vc = VC(config)
    vc.get_vc(name)

    _state.update(
        vc=vc,
        index=index,
        speaker=speaker,
        ready=True,
        device=str(getattr(config, "device", "unknown")),
    )
    log("ready model=%s device=%s index=%s" % (name, _state["device"], os.path.basename(index)))


def load_seedvc():
    from api import seedvc_engine

    seedvc_engine.load(
        SEEDVC_ROOT,
        SEEDVC_REF,
        SEEDVC_CKPT,
        SEEDVC_CONFIG,
        steps=SEEDVC_STEPS,
        cfg_rate=SEEDVC_CFG,
    )
    _state.update(
        ready=True,
        device=seedvc_engine.STATE["device"],
        model=os.path.basename(SEEDVC_CKPT),
    )
    log("ready engine=seedvc device=%s ref=%s" % (_state["device"], os.path.basename(SEEDVC_REF)))


def _band(x, fs, lo, hi, order=2):
    from scipy import signal

    nyq = fs / 2.0
    lo = max(20.0, min(lo, nyq * 0.95))
    hi = max(lo + 50.0, min(hi, nyq * 0.98))
    return signal.sosfilt(
        signal.butter(order, [lo / nyq, hi / nyq], btype="bandpass", output="sos"), x
    )


def _apply_gain_db(x, fs, lo, hi, db, order=2):
    if not db:
        return x
    gain = 10 ** (db / 20.0) - 1.0
    return x + gain * _band(x, fs, lo, hi, order)


def _eq(x, fs):
    """Cut the body, lift the presence, add air, roll off the invented top.

    Done after the 48 kHz resample so every cut sits where it was designed to.
    """
    from scipy import signal

    nyq = fs / 2.0
    y = signal.sosfilt(
        signal.butter(2, EQ_RUMBLE_HZ / nyq, btype="highpass", output="sos"), x
    )
    y = _apply_gain_db(y, fs, 120, 380, EQ_BODY_DB)      # thickness / mud
    y = _apply_gain_db(y, fs, 400, 900, EQ_LOWMID_DB)    # boxiness
    y = _apply_gain_db(y, fs, 1800, 4200, EQ_PRESENCE_DB)  # intelligibility
    y = _apply_gain_db(y, fs, 4500, 8000, EQ_AIR_DB)     # openness
    if EQ_LOWPASS_HZ and EQ_LOWPASS_HZ < nyq:
        y = signal.sosfilt(
            signal.butter(4, EQ_LOWPASS_HZ / nyq, btype="lowpass", output="sos"), y
        )
    return y


def finalize(src, dst, use_eq=None):
    import librosa
    import numpy as np
    import soundfile as sf

    y, fs = sf.read(src, always_2d=True)
    x = y.mean(axis=1).astype(np.float64)
    out_sr = 48000
    if fs != out_sr:
        x = librosa.resample(
            x.astype(np.float32), orig_sr=fs, target_sr=out_sr, res_type="soxr_vhq"
        ).astype(np.float64)
        fs = out_sr
    if use_eq is None:
        use_eq = EQ_ENABLE
    if use_eq:
        try:
            x = _eq(x, fs)
        except Exception as exc:  # never let tone shaping break playback
            log("eq skipped: %s" % exc)
    rms = float(np.sqrt((x ** 2).mean()) + 1e-12)
    x = x * 10 ** ((TARGET_RMS - 20 * np.log10(rms)) / 20)
    peak = float(np.abs(x).max())
    if peak > 0.92:
        x = x / peak * 0.92
    sf.write(dst, x.astype(np.float32), fs, subtype="PCM_24")


def convert(src, dst, pitch, f0_method=None, index_rate=None, protect=None, eq=None, rms_mix=None):
    started = time.time()
    if ENGINE == "seedvc":
        # Zero-shot conversion copies the source prosody, so the RVC pitch knob
        # has no meaning here; it is accepted and ignored on purpose.
        from api import seedvc_engine

        raw = dst + ".raw.wav"
        with _lock:
            seedvc_engine.convert(src, raw)
        try:
            use_eq = EQ_ENABLE if eq is None else eq
            finalize(raw, dst, use_eq)
        finally:
            if os.path.exists(raw):
                try:
                    os.remove(raw)
                except OSError:
                    pass
        _state["calls"] += 1
        return int((time.time() - started) * 1000)

    method = (f0_method or F0_METHOD).strip() or F0_METHOD
    rate = INDEX_RATE if index_rate is None else float(index_rate)
    prot = PROTECT if protect is None else float(protect)
    mix = RMS_MIX if rms_mix is None else float(rms_mix)
    with _lock:
        vc = _state["vc"]
        if vc is None:
            raise RuntimeError("voice engine not ready")
        status, result = vc.vc_single(
            _state["speaker"],
            src,
            int(pitch),
            method,
            _state["index"],
            rate,
            0,
            mix,
            prot,
        )
    if not result or result[0] is None or result[1] is None:
        raise RuntimeError("conversion failed: %s" % status)
    raw = dst + ".raw.wav"
    try:
        import soundfile as sf

        sf.write(raw, result[1], int(result[0]))
        use_eq = EQ_ENABLE if eq is None else eq
        finalize(raw, dst, use_eq)
    finally:
        if os.path.exists(raw):
            try:
                os.remove(raw)
            except OSError:
                pass
    _state["calls"] += 1
    return int((time.time() - started) * 1000)


class Handler(BaseHTTPRequestHandler):
    server_version = "VoiceWorker/1.0"

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.split("?")[0] == "/health":
            self._send(
                200,
                {
                    "ready": _state["ready"],
                    "engine": ENGINE,
                    "model": _state.get("model") or MODEL,
                    "device": _state["device"],
                    "calls": _state["calls"],
                    "error": _state["error"],
                },
            )
            return
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path.split("?")[0] != "/convert":
            self._send(404, {"error": "not found"})
            return
        if not _state["ready"]:
            self._send(503, {"ok": False, "error": _state["error"] or "loading"})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            src = os.path.abspath(payload["src"])
            dst = os.path.abspath(payload["dst"])
            pitch = int(payload.get("pitch", 0) or 0)
            f0_method = payload.get("f0") or None
            index_rate = payload.get("index")
            protect = payload.get("protect")
            rms_mix = payload.get("rms")
            eq = payload.get("eq")
            if eq is not None:
                eq = bool(int(eq)) if str(eq).isdigit() else str(eq).lower() not in {"0", "off", "false"}
            if not os.path.isfile(src):
                raise FileNotFoundError(src)
            ms = convert(src, dst, pitch, f0_method, index_rate, protect, eq, rms_mix)
            self._send(200, {"ok": True, "dst": dst, "ms": ms})
        except Exception as exc:
            log("convert error: %s" % exc)
            log(traceback.format_exc()[-800:])
            self._send(500, {"ok": False, "error": str(exc)})


class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    thread = threading.Thread(target=lambda: _safe_load(), daemon=True)
    thread.start()
    server = ThreadedHTTPServer(("127.0.0.1", PORT), Handler)
    log("listening on 127.0.0.1:%d" % PORT)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


def _safe_load():
    try:
        load_engine()
    except Exception as exc:
        _state["error"] = str(exc)
        log("load failed: %s" % exc)
        log(traceback.format_exc()[-1200:])


if __name__ == "__main__":
    main()
