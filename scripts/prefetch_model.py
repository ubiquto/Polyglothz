"""Download the NLLB snapshot into ./models so the service can run fully offline.

Run this once on a machine that still has internet:

    .\\.venv\\Scripts\\python.exe scripts\\prefetch_model.py

If huggingface.co is slow or blocked, point HF_ENDPOINT at a mirror first:

    $env:HF_ENDPOINT = "https://hf-mirror.com"
    .\\.venv\\Scripts\\python.exe scripts\\prefetch_model.py

Only one weight format is fetched (safetensors when available, otherwise
pytorch_model.bin). Nothing else in the repo duplicates 2.5 GB.
"""
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "api"))

from config import MODEL_ID, MODEL_PATH  # noqa: E402


def main() -> int:
    try:
        from huggingface_hub import HfApi, snapshot_download
    except ImportError:
        print("huggingface_hub is missing. Install it first:", file=sys.stderr)
        print(r"  .\.venv\Scripts\python.exe -m pip install huggingface_hub", file=sys.stderr)
        return 2

    print(f"repo      : {MODEL_ID}")
    print(f"target dir: {MODEL_PATH}")
    endpoint = os.getenv("HF_ENDPOINT")
    if endpoint:
        print(f"endpoint  : {endpoint}")

    api = HfApi()
    try:
        files = list(api.list_repo_files(MODEL_ID))
    except Exception as exc:  # noqa: BLE001 - surface the real reason to the user
        print(f"cannot list repo files: {exc}", file=sys.stderr)
        print("hint: set HF_ENDPOINT=https://hf-mirror.com and retry", file=sys.stderr)
        return 3

    weights = [f for f in files if f.endswith(".safetensors")]
    if not weights:
        weights = [f for f in files if f.endswith(".bin") and "pytorch_model" in f]
    if not weights:
        print("no weight file found in the repo listing", file=sys.stderr)
        return 4

    wanted = [
        f
        for f in files
        if f.endswith((".json", ".model", ".spm", ".txt")) and "/" not in f
    ] + weights

    print(f"downloading {len(wanted)} files (weights: {', '.join(weights)})")
    MODEL_PATH.mkdir(parents=True, exist_ok=True)
    snapshot_download(
        repo_id=MODEL_ID,
        local_dir=str(MODEL_PATH),
        allow_patterns=wanted,
    )

    total = sum(p.stat().st_size for p in MODEL_PATH.rglob("*") if p.is_file())
    print(f"done, {total / 1e9:.2f} GB in {MODEL_PATH}")
    print("now set OFFLINE=1 in .env and start with scripts\\run.ps1")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
