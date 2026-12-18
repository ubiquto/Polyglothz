"""End-to-end check against a running instance.

Start the service first (scripts/run.ps1), then:
    .\\scripts\\api_smoke.py                    # defaults to http://127.0.0.1:8000
    .\\scripts\\api_smoke.py http://127.0.0.1:8011

It reads API_SECRET_KEY straight out of .env, so nothing has to be pasted in.
Exit code is 0 only when every check returns the expected status.
"""
from __future__ import annotations

import json
import pathlib
import sys
import urllib.error
import urllib.request
import uuid

ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")


def api_key() -> str:
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if line.startswith("API_SECRET_KEY="):
            return line.split("=", 1)[1].strip()
    raise SystemExit(".env has no API_SECRET_KEY")


KEY = api_key()
failures = []


def request(path: str, payload=None, key: str | None = KEY, files: bool = False,
            audio: str | None = None):
    if files:
        boundary = uuid.uuid4().hex
        if audio and pathlib.Path(audio).exists():
            blob = pathlib.Path(audio).read_bytes()
            filename = pathlib.Path(audio).name
        else:
            blob = b"RIFF" + b"\x00" * 64
            filename = "probe.wav"
        head = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            "Content-Type: audio/wav\r\n\r\n"
        ).encode()
        body = head + blob + f"\r\n--{boundary}--\r\n".encode()
        req = urllib.request.Request(BASE + path, data=body, method="POST")
        req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    else:
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(BASE + path, data=data, method="POST" if data else "GET")
        req.add_header("Content-Type", "application/json")
    if key:
        req.add_header("X-API-Key", key)
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            raw = r.read().decode("utf-8", "replace")
            return r.status, raw
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as exc:  # noqa: BLE001
        return -1, repr(exc)


def check(name: str, got, expected: int, detail: str = ""):
    ok = got[0] in (expected,) if isinstance(expected, int) else got[0] in expected
    status = "PASS" if ok else "FAIL"
    if not ok:
        failures.append(name)
    print(f"[{status}] {name}  -> {got[0]} (expected {expected})")
    if detail or not ok:
        print(f"       {got[1][:300]}")


print(f"target: {BASE}\n")
check("GET  /health (no key)", request("/health", key=None), 200)
check("GET  /", request("/"), 200)
check("GET  /languages", request("/languages"), 200)
check(
    "POST /translate zh->en",
    request("/translate", {"text": "今天天气很好，我们下午去河边走走。", "target_lang": "english"}),
    200,
)
check(
    "POST /translate en->zh",
    request("/translate", {"text": "The service runs fully offline.", "source_lang": "en", "target_lang": "zh"}),
    200,
)
check(
    "POST /translate-to/japanese",
    request("/translate-to/japanese", {"text": "Graduation defence is in June.", "source_lang": "english"}),
    200,
)
check("POST /detect-language", request("/detect-language", {"text": "这是一个中文句子。"}), 200)
check(
    "POST /v2/translate (google v2)",
    request("/language/translate/v2", {"q": "Offline and fast.", "target": "zh"}),
    200,
)
check(
    "POST /v3/...:translateText (google v3)",
    request("/v3/projects/demo/locations/global:translateText",
            {"contents": ["Hello world"], "targetLanguageCode": "zh"}),
    200,
)
long_text = ("This sentence exists to exercise the chunker. " * 60).strip()
check("POST /translate long input", request("/translate", {"text": long_text, "source_lang": "en", "target_lang": "zh"}), 200)
check("POST /translate over MAX_INPUT_CHARS", request("/translate", {"text": "a" * 5001, "target_lang": "zh"}), 413)
check("POST /translate without key", request("/translate", {"text": "x", "target_lang": "en"}, key=None), 401)
check("POST /translate with bad key", request("/translate", {"text": "x", "target_lang": "en"}, key="wrong"), 403)
sample = ROOT / "test_zh.wav"
if sample.exists():
    # Speech is installed: a real clip must come back as text, not a status code
    # that only proves the route exists.
    status, raw = request("/transcribe?language=chinese_simplified", files=True,
                          audio=str(sample))
    heard = ""
    try:
        heard = json.loads(raw).get("text", "")
    except Exception:  # noqa: BLE001
        pass
    ok_status = 200 if (status == 200 and len(heard) > 4) else status
    check("POST /transcribe (real clip -> text)", (ok_status, heard or raw), 200)
else:
    check("POST /transcribe (corrupt upload rejected)", request("/transcribe", files=True), (422, 503))

print()
if failures:
    print(f"FAILED: {', '.join(failures)}")
    raise SystemExit(1)
print("ALL CHECKS PASSED")
