"""Call /speak over HTTP and save the WAV.

  python scripts/tts_http_sample.py ja
  python scripts/tts_http_sample.py ko
"""
import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

TEXTS = {
    "ko": (
        "\uc548\ub155\ud558\uc138\uc694. \uc624\ub298 \uc11c\uc6b8\uc740 \ub9d1\uac8c \uac1c\uc5c8\uc9c0\ub9cc "
        "\ubc14\ub78c\uc774 \ucc28\uac11\uc2b5\ub2c8\ub2e4. \uc800\ub140\uc5d0 \ud55c\uac15\uc5d0\uc11c "
        "\uc0b0\ucc45\ud558\ub294 \uc0ac\ub78c\ub4e4\uc744 \ub9ce\uc774 \ubcf4\uc558\uc2b5\ub2c8\ub2e4."
    ),
    "ja": (
        "\u3053\u3093\u306b\u3061\u306f\u3002\u4eca\u65e5\u306e\u6771\u4eac\u306f\u6674\u308c\u3066\u3044\u307e\u3059\u304c\u3001"
        "\u98a8\u304c\u51b7\u305f\u3044\u3067\u3059\u306d\u3002\u5915\u65b9\u3001\u9685\u7530\u5ddd\u3067\u6563\u6b69\u3057\u3066"
        "\u3044\u308b\u4eba\u3092\u305f\u304f\u3055\u3093\u898b\u307e\u3057\u305f\u3002"
    ),
    "ug": (
        "\u064a\u0627\u062e\u0634\u0649\u0645\u06c7\u0633\u0649\u0632\u060c "
        "\u0628\u06c8\u06af\u06c8\u0646 \u06be\u0627\u06cb\u0627 "
        "\u0646\u0627\u06be\u0627\u064a\u0649\u062a\u0649 \u064a\u0627\u062e\u0634\u0649."
    ),
    "kk": (
        "\u0421\u04d9\u043b\u0435\u043c\u0435\u0442\u0441\u0456\u0437 \u0431\u0435, "
        "\u0431\u04af\u0433\u0456\u043d \u0430\u0443\u0430 \u0440\u0430\u0439\u044b \u0436\u0430\u049b\u0441\u044b."
    ),
}


def api_key():
    with open(os.path.join(ROOT, ".env"), "r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip().startswith("API_SECRET_KEY"):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def main():
    language = sys.argv[1] if len(sys.argv) > 1 else "ko"
    suffix = "melo" if language in ("ko", "ja") else "live"
    out = os.path.join(
        ROOT, "docs", "voice-tuning", "multilang", "http_%s_%s.wav" % (language, suffix)
    )
    body = json.dumps({"text": TEXTS[language], "language": language}).encode("utf-8")
    request = urllib.request.Request(
        "http://127.0.0.1:8000/speak",
        data=body,
        headers={"Content-Type": "application/json", "X-API-Key": api_key()},
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        payload = response.read()
        engine = response.headers.get("X-TTS-Engine", "")
    with open(out, "wb") as handle:
        handle.write(payload)
    print("engine", engine, "bytes", len(payload), out)


if __name__ == "__main__":
    main()
