# -*- coding: utf-8 -*-
"""Load the resident Seed-VC engine and convert one file (ASCII-only checks).

Usage: python scripts/seedvc_engine_check.py <src> <dst>
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from api import seedvc_engine  # noqa: E402


def main():
    src = sys.argv[1]
    dst = sys.argv[2]
    t0 = time.time()
    seedvc_engine.load(
        os.path.join(ROOT, "third_party", "seed-vc-main"),
        os.path.join(ROOT, "docs", "voice-tuning", "seedvc", "ref_user.wav"),
        r"checkpoints\DiT_seed_v2_uvit_whisper_small_wavenet_bigvgan_pruned.pth",
        r"configs\presets\config_dit_mel_seed_uvit_whisper_small_wavenet.yml",
        steps=30,
        cfg_rate=0.7,
    )
    print("load %.1fs" % (time.time() - t0))
    ms = seedvc_engine.convert(src, dst)
    print("convert %dms -> %s (%d bytes)" % (ms, dst, os.path.getsize(dst)))


if __name__ == "__main__":
    main()
