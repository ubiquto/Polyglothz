# -*- coding: utf-8 -*-
"""Exercise the live /speak endpoint with the resident Seed-VC engine.

Posts three requests (Kazakh short, Kazakh long, Uyghur short), saves the wavs
under docs/voice-tuning/seedvc-live and prints the engine/clone response headers.
"""
import io
import json
import os
import sys
import urllib.request
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "voice-tuning", "seedvc-live")

KK_SHORT = "Бүгін ауа райы жақсы, күн ашық."
KK_LONG = (
    "Бүгін ауа райы жақсы, күн ашық. Біз таңертең жүріп, саяхаттауды жоспарладық. "
    "Бұл жол ұзақ болса да, кездесулер көп болады."
)
UG_SHORT = "بۈگۈن ھاۋا رايى ياخشى، كۈن ئوچۇق."


def api_key():
    path = os.path.join(ROOT, ".env")
    with open(path, "r", encoding="utf-8-sig") as fh:
        for line in fh:
            line = line.strip()
            if line.startswith("API_SECRET_KEY"):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def speak(text, lang, tag):
    body = json.dumps({"text": text, "language": lang, "voice": "clone"}).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:8000/speak",
        data=body,
        headers={"Content-Type": "application/json", "X-API-Key": api_key()},
    )
    with urllib.request.urlopen(req, timeout=600) as resp:
        audio = resp.read()
        heads = {k.lower(): v for k, v in resp.headers.items()}
    dst = os.path.join(OUT, tag + ".wav")
    with open(dst, "wb") as fh:
        fh.write(audio)
    info = {}
    try:
        with wave.open(io.BytesIO(audio), "rb") as h:
            info = {"sr": h.getframerate(), "ch": h.getnchannels(), "frames": h.getnframes()}
    except Exception as exc:
        info = {"err": str(exc)}
    line = "%-10s engine=%s voice=%s clone_ok=%s clone_ms=%s sr=%s dur=%s bytes=%d" % (
        tag,
        heads.get("x-tts-engine"),
        heads.get("x-tts-voice"),
        heads.get("x-tts-clone-ok"),
        heads.get("x-tts-clone-ms"),
        info.get("sr"),
        heads.get("x-tts-duration"),
        len(audio),
    )
    print(line)
    return line


def main():
    os.makedirs(OUT, exist_ok=True)
    lines = [
        speak(KK_SHORT, "kk", "kk_short"),
        speak(KK_LONG, "kk", "kk_long"),
        speak(UG_SHORT, "ug", "ug_short"),
    ]
    with open(os.path.join(OUT, "headers.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
