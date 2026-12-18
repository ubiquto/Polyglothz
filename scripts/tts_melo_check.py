"""Check the MeloTTS routes (ko, ja) end to end through api/tts.py.

  python scripts/tts_melo_check.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from api import tts  # noqa: E402

OUT = os.path.join(ROOT, "docs", "voice-tuning", "multilang")
os.makedirs(OUT, exist_ok=True)

LINES = {
    "ko": "\uc548\ub155\ud558\uc138\uc694. \uc624\ub298\uc740 \ub0a0\uc528\uac00 \uc88b\uc2b5\ub2c8\ub2e4.",
    "ja": "\u3053\u3093\u306b\u3061\u306f\u3002\u4eca\u65e5\u306f\u3044\u3044\u5929\u6c17\u3067\u3059\u306d\u3002",
}


def main():
    for code in ("ko", "ja"):
        print(code, "->", tts.resolve(code))
    print("de ->", tts.resolve("de"))
    print("melo_languages", tts.status()["melo_languages"])

    for code, text in LINES.items():
        result = tts.synthesize(text, code)
        path = os.path.join(OUT, "api_%s_melo.wav" % code)
        with open(path, "wb") as handle:
            handle.write(result["audio"])
        print(code, result["engine"], result["voice"], result["sample_rate"],
              result["duration"], os.path.getsize(path))


if __name__ == "__main__":
    main()
