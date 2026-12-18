"""Try every Piper candidate for the languages the batch script gave up on.

The batch downloader stops after four candidates; some languages have more, and
the mirror holds only a subset, so an exhaustive pass occasionally still lands a
voice. Read-only: it only downloads into models/piper-<code>.

  python scripts/retry_piper_exhaustive.py sk sr af eu et ka lb
"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

import fetch_all_piper as fap  # noqa: E402
import fetch_piper_voice as fpv  # noqa: E402

MODELS = os.path.join(ROOT, "models")


def main():
    codes = sys.argv[1:] or ["sk", "sr", "af", "eu", "et", "ka", "lb"]
    proxy = fpv.system_proxy()
    catalogue = fap.load_catalogue(proxy)
    for code in codes:
        outdir = os.path.join(MODELS, "piper-%s" % code)
        if os.path.isdir(outdir) and any(n.endswith(".onnx") for n in os.listdir(outdir)):
            print("[%s] already installed" % code, flush=True)
            continue
        candidates = fap.pick_all(catalogue, code)
        print("[%s] %d candidates: %s" % (code, len(candidates), candidates), flush=True)
        for voice in candidates:
            command = [sys.executable, os.path.join(HERE, "fetch_piper_voice.py"),
                       voice, outdir]
            if proxy:
                command += ["--proxy", proxy]
            result = subprocess.run(command, capture_output=True, text=True, timeout=900)
            if result.returncode == 0:
                print("[%s] ok <- %s" % (code, voice), flush=True)
                break
            print("[%s] miss %s" % (code, voice.split("/")[2]), flush=True)
        else:
            print("[%s] nothing in the mirror" % code, flush=True)


if __name__ == "__main__":
    main()
