"""Download one best Piper voice for each requested language.

Picks the best available tier per language (high > medium > low), prefers the
standard region (es_ES over es_AR, pt_BR over pt_PT...), and skips languages
whose folder already holds an ONNX, so re-running resumes instead of restarting.

  python scripts/fetch_all_piper.py                # the 55 languages we can add
  python scripts/fetch_all_piper.py de fr ru       # just these
  python scripts/fetch_all_piper.py --all          # every Piper language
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

import fetch_piper_voice as fpv  # noqa: E402

VOICES_JSON = os.path.join(os.environ.get("TEMP", "."), "tr_voices.json")
MODELS = os.path.join(ROOT, "models")
MANIFEST = os.path.join(ROOT, "docs", "voice-manifest.json")

DEFAULT_TARGETS = [
    "af", "sq", "ar", "hy", "eu", "bn", "bg", "ca", "cs", "da", "nl", "et",
    "fi", "fr", "ka", "de", "el", "gu", "he", "hi", "hu", "is", "id", "it",
    "ja", "kn", "ko", "lv", "lt", "lb", "ml", "mr", "ne", "no", "fa", "pl",
    "pt", "ro", "ru", "sr", "si", "sk", "sl", "es", "sw", "sv", "ta", "te",
    "th", "tr", "uk", "ur", "uz", "vi", "cy",
]

# A big "high" voice in a non-standard region is not what someone means by
# "Spanish" or "Portuguese"; keep the region that matches the language name.
PREFERRED_REGION = {
    "es": "ES", "pt": "BR", "ar": "JO", "en": "US", "zh": "CN", "de": "DE",
    "fr": "FR", "it": "IT", "ru": "RU", "nl": "NL", "ca": "ES", "sr": "RS",
    "no": "NO", "sw": "CD", "ur": "PK", "fa": "IR", "hi": "IN", "bn": "BD",
    "ta": "IN", "te": "IN", "ml": "IN", "mr": "IN", "gu": "IN", "kn": "IN",
    "ne": "NP", "si": "LK", "th": "TH", "vi": "VN", "tr": "TR", "uz": "UZ",
    "kk": "KZ", "uk": "UA", "pl": "PL", "cs": "CZ", "sk": "SK", "sl": "SI",
    "hr": "HR", "bg": "BG", "ro": "RO", "hu": "HU", "el": "GR", "da": "DK",
    "sv": "SE", "fi": "FI", "et": "EE", "lv": "LV", "lt": "LT", "is": "IS",
    "sq": "AL", "hy": "AM", "ka": "GE", "az": "AZ", "lb": "LU", "cy": "GB",
}

TIER = {"high": 3, "medium": 2, "low": 1, "x_low": 0}


def load_catalogue(proxy):
    if not os.path.isfile(VOICES_JSON):
        raw = fpv.fetch_small(fpv.HF_RAW + "voices.json", proxy, limit=8 * 1024 * 1024)
        with open(VOICES_JSON, "wb") as handle:
            handle.write(raw)
    with open(VOICES_JSON, "r", encoding="utf-8") as handle:
        return json.load(handle)


def pick_all(catalogue, code):
    """Every voice for a language family, best first.

    The mirror does not carry every file, so the caller walks this list until one
    download succeeds instead of giving up on the language.
    """
    scored = []
    for key, meta in catalogue.items():
        lang = meta.get("language") or {}
        if (lang.get("family") or "").lower() != code:
            continue
        onnx = ""
        size = 0
        for path, info in (meta.get("files") or {}).items():
            if path.endswith(".onnx"):
                onnx, size = path, int(info.get("size_bytes") or 0)
        if not onnx:
            continue
        region = (lang.get("region") or "").upper()
        pref = PREFERRED_REGION.get(code)
        scored.append((
            1 if (pref and region == pref) else 0,
            TIER.get((meta.get("quality") or "").lower(), 0),
            size,
            onnx,
        ))
    scored.sort(reverse=True)
    return ["/".join(onnx.split("/")[:-1]) for _, _, size, onnx in scored]


def download_one(code, candidates, proxy, outdir):
    """Try the ranked voices for one language until one lands."""
    for voice in candidates[:4]:
        print("[%s] try %s" % (code, voice), flush=True)
        command = [sys.executable, os.path.join(HERE, "fetch_piper_voice.py"),
                   voice, outdir]
        if proxy:
            command += ["--proxy", proxy]
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=1800)
        except subprocess.TimeoutExpired:
            print("[%s] timeout on %s" % (code, voice), flush=True)
            continue
        if result.returncode == 0:
            size = 0
            for name in os.listdir(outdir):
                if name.endswith(".onnx"):
                    size = os.path.getsize(os.path.join(outdir, name))
            print("[%s] ok %.1f MB (%s)" % (code, size / 1048576.0, voice), flush=True)
            return {"voice": voice, "onnx_mb": round(size / 1048576.0, 1), "status": "ok"}
        detail = " | ".join((result.stderr or result.stdout or "").strip().splitlines()[-2:])
        print("[%s] failed %s" % (code, detail[-100:]), flush=True)
        # A half-downloaded chunk set must not poison the next candidate.
        for name in os.listdir(outdir) if os.path.isdir(outdir) else []:
            if ".part" in name:
                try:
                    os.remove(os.path.join(outdir, name))
                except OSError:
                    pass
    return {"voice": candidates[0] if candidates else "",
            "status": "failed", "detail": "all candidates rejected by the mirror"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("codes", nargs="*")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--proxy", default=None)
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args()

    proxy = args.proxy or fpv.system_proxy()
    catalogue = load_catalogue(proxy)
    print("proxy: %s  jobs: %d" % (proxy or "(none)", args.jobs), flush=True)

    if args.all:
        codes = sorted({(m.get("language") or {}).get("family", "").lower()
                        for m in catalogue.values()} - {""})
    else:
        codes = args.codes or DEFAULT_TARGETS

    manifest = {}
    if os.path.isfile(MANIFEST):
        try:
            with open(MANIFEST, "r", encoding="utf-8") as handle:
                manifest = json.load(handle)
        except ValueError:
            manifest = {}

    todo = []
    skipped = 0
    for code in codes:
        outdir = os.path.join(MODELS, "piper-%s" % code)
        if os.path.isdir(outdir) and any(n.endswith(".onnx") for n in os.listdir(outdir)):
            print("[%s] skip (present)" % code, flush=True)
            skipped += 1
            continue
        candidates = pick_all(catalogue, code)
        if not candidates:
            print("[%s] no voice in catalogue" % code, flush=True)
            manifest[code] = {"voice": "", "status": "no-voice"}
            continue
        todo.append((code, candidates, os.path.join(MODELS, "piper-%s" % code)))

    print("queued %d, skipped %d" % (len(todo), skipped), flush=True)

    lock = threading.Lock()

    def worker(item):
        code, candidates, outdir = item
        entry = download_one(code, candidates, proxy, outdir)
        with lock:
            manifest[code] = entry
            with open(MANIFEST, "w", encoding="utf-8") as handle:
                json.dump(manifest, handle, ensure_ascii=False, indent=2)

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        list(pool.map(worker, todo))

    ok = sum(1 for v in manifest.values() if v.get("status") == "ok")
    bad = [k for k, v in manifest.items() if v.get("status") != "ok"]
    print("", flush=True)
    print("installed=%d  not-installed=%d" % (ok, len(bad)), flush=True)
    if bad:
        print("missing: %s" % ", ".join(sorted(bad)), flush=True)
    print("manifest: %s" % MANIFEST, flush=True)


if __name__ == "__main__":
    main()
