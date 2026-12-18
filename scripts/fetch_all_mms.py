"""Download MMS-TTS voices for every language Piper has no voice for.

One folder per language under models/mms-tts-<code>; existing folders are
skipped so re-running resumes. Languages already covered by a Piper voice are
left alone: Piper sounds better and costs less disk.

  python scripts/fetch_all_mms.py                 # every gap in MMS_ISO
  python scripts/fetch_all_mms.py rus pol tur     # just these
"""

import argparse
import concurrent.futures
import json
import os
import subprocess
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

import fetch_mms_voice as fmv  # noqa: E402
import fetch_piper_voice as fpv  # noqa: E402
from api.tts import MMS_ISO, piper_ready  # noqa: E402

MODELS = os.path.join(ROOT, "models")
MANIFEST = os.path.join(ROOT, "docs", "voice-manifest-mms.json")


def has_voice(kind):
    folder = os.path.join(MODELS, "mms-tts-%s" % kind)
    return os.path.isfile(os.path.join(folder, "model.safetensors"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("kinds", nargs="*")
    parser.add_argument("--proxy", default=None)
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args()

    proxy = args.proxy or fpv.system_proxy()
    if args.kinds:
        targets = [(code, os.path.splitext(os.path.basename(code))[0]) for code in args.kinds]
        targets = [(iso, iso) for iso, _ in targets]
    else:
        targets = [(iso, kind) for iso, kind in sorted(MMS_ISO.items())
                   if not piper_ready(iso)]

    print("proxy : %s" % (proxy or "(none)"), flush=True)
    print("target: %d languages" % len(targets), flush=True)

    manifest = {}
    if os.path.isfile(MANIFEST):
        try:
            with open(MANIFEST, "r", encoding="utf-8") as handle:
                manifest = json.load(handle)
        except ValueError:
            manifest = {}

    queue = []
    for iso, kind in targets:
        if has_voice(kind):
            print("[%s] skip (present)" % iso, flush=True)
            manifest[iso] = {"kind": kind, "status": "ok"}
            continue
        queue.append((iso, kind))

    lock = threading.Lock()

    def worker(item):
        iso, kind = item
        outdir = os.path.join(MODELS, "mms-tts-%s" % kind)
        print("[%s] get %s" % (iso, kind), flush=True)
        command = [sys.executable, "-u", os.path.join(HERE, "fetch_mms_voice.py"),
                   kind, outdir]
        if proxy:
            command += ["--proxy", proxy]
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=2400)
        except subprocess.TimeoutExpired:
            entry = {"kind": kind, "status": "timeout"}
        else:
            entry = ({"kind": kind, "status": "ok", "mb": round(os.path.getsize(
                os.path.join(outdir, "model.safetensors")) / 1048576.0, 1)}
                if result.returncode == 0 else
                {"kind": kind, "status": "failed",
                 "detail": (result.stderr or "").strip().splitlines()[-1:]})
        with lock:
            manifest[iso] = entry
            with open(MANIFEST, "w", encoding="utf-8") as handle:
                json.dump(manifest, handle, ensure_ascii=False, indent=2)
        print("[%s] %s" % (iso, entry["status"]), flush=True)

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        list(pool.map(worker, queue))

    ok = sorted(k for k, v in manifest.items() if v.get("status") == "ok")
    bad = sorted(k for k, v in manifest.items() if v.get("status") != "ok")
    print("", flush=True)
    print("mms installed=%d" % len(ok), flush=True)
    print("mms ok: %s" % ", ".join(ok), flush=True)
    if bad:
        print("mms failed: %s" % ", ".join(bad), flush=True)


if __name__ == "__main__":
    main()
