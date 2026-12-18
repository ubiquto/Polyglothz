"""Offline smoke test: load the local NLLB snapshot and translate one sentence.

Usage (from the repo root, venv python):
    .\\scripts\\smoke_test.py

It sets the HuggingFace offline flags itself, so a missing file fails loudly and
no network access is attempted.
"""
from __future__ import annotations

import os
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
MODEL_DIR = ROOT / "models" / "nllb-200-distilled-600M"

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

if not (MODEL_DIR / "config.json").exists():
    sys.exit(f"model snapshot missing: {MODEL_DIR}  (run scripts/fetch_assets.ps1)")

import torch  # noqa: E402
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer  # noqa: E402

device = "cuda" if torch.cuda.is_available() else "cpu"
dtype = torch.float16 if device == "cuda" else torch.float32

print(f"torch      : {torch.__version__}")
print(f"cuda       : {torch.cuda.is_available()}"
      + (f"  ({torch.cuda.get_device_name(0)})" if device == "cuda" else ""))
print(f"model      : {MODEL_DIR}")

t0 = time.time()
tok = AutoTokenizer.from_pretrained(str(MODEL_DIR), local_files_only=True)
model = AutoModelForSeq2SeqLM.from_pretrained(
    str(MODEL_DIR), torch_dtype=dtype, local_files_only=True
).to(device).eval()
print(f"loaded in  : {time.time() - t0:.1f}s on {device} ({dtype})")

SAMPLES = [
    ("zho_Hans", "eng_Latn", "离线翻译跑通了，模型完全在本机。"),
    ("eng_Latn", "zho_Hans", "No language left behind."),
    ("zho_Hans", "fra_Latn", "伊犁师范大学的毕业设计答辩在六月。"),
]

for src, tgt, text in SAMPLES:
    if src == "zho_Hans":
        tok.src_lang = "zho_Hans"
    else:
        tok.src_lang = src
    bos = tok.convert_tokens_to_ids(tgt)
    batch = tok(text, return_tensors="pt").to(device)
    t1 = time.time()
    with torch.inference_mode():
        out = model.generate(
            **batch,
            forced_bos_token_id=bos,
            max_new_tokens=256,
            num_beams=1,
        )
    dt = time.time() - t1
    print(f"\n[{src} -> {tgt}] {dt*1000:.0f} ms")
    print(f"  in : {text}")
    print(f"  out: {tok.batch_decode(out, skip_special_tokens=True)[0]}")

print("\nSMOKE TEST OK")
