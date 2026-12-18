"""Report, per app language, which offline engine can actually speak it.

Reads the language list the web UI shows (so the numbers match the product) and
asks api.tts.resolve() the same question /speak asks.

  python scripts/tts_coverage_now.py            # print + write docs/tts-coverage.json
"""

import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import api.tts as tts  # noqa: E402

OUT = os.path.join(ROOT, "docs", "tts-coverage.json")


def api_key():
    with open(os.path.join(ROOT, ".env"), "r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip().startswith("API_SECRET_KEY="):
                return line.split("=", 1)[1].strip()
    return ""


def language_names():
    request = urllib.request.Request("http://127.0.0.1:8000/languages",
                                     headers={"X-API-Key": api_key()})
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))
    raw = payload.get("targets") or payload.get("languages") or []
    names = [x if isinstance(x, str) else (x.get("code") or x.get("language") or "")
             for x in raw]
    return sorted({n for n in names if n})


def main():
    names = language_names()
    rows = []
    for name in names:
        engine, key = "", ""
        try:
            engine, key = tts.resolve(name)
        except tts.UnsupportedTtsLanguage:
            engine = ""
        rows.append({"language": name, "engine": engine, "voice": key})

    by_engine = {}
    for row in rows:
        by_engine.setdefault(row["engine"] or "none", []).append(row["language"])

    print("app languages : %d" % len(rows))
    for engine in sorted(by_engine, key=lambda k: -len(by_engine[k])):
        print("  %-6s %3d" % (engine or "-", len(by_engine[engine])))
    missing = by_engine.get("none", [])
    print("")
    print("no voice (%d): %s" % (len(missing), ", ".join(missing)))

    payload = {
        "total": len(rows),
        "by_engine": {k: sorted(v) for k, v in by_engine.items()},
        "rows": rows,
    }
    with open(OUT, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    print("")
    print("written: %s" % OUT)


if __name__ == "__main__":
    main()
