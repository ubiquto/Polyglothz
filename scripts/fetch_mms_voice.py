"""Download one MMS-TTS (VITS) voice from the gitcode LFS mirror.

The Piper mirror only carries part of the catalogue, so languages whose Piper
voice is missing fall back to Meta's MMS-TTS checkout for that language. Each
one is a self-contained 140 MB folder (config + weights + tokenizer) that the
same transformers VITS code already used for Uyghur and Kazakh can load.

  python scripts/fetch_mms_voice.py rus models/mms-tts-rus
  python scripts/fetch_mms_voice.py jpn models/mms-tts-jpn --proxy http://127.0.0.1:7890

Mirror layout mirrors HuggingFace 1:1, so the LFS object id must be read from
the HF tree listing first; the mirror keys blobs by sha256.
"""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import fetch_piper_voice as fpv  # noqa: E402

HF_RAW = "https://huggingface.co/facebook/mms-tts-%s/raw/main/%s"
HF_TREE = "https://huggingface.co/api/models/facebook/mms-tts-%s/tree/main"
LFS_BATCH = "https://gitcode.com/hf_mirrors/facebook/mms-tts-%s.git/info/lfs/objects/batch"

SMALL_FILES = ["config.json", "vocab.json", "tokenizer_config.json",
               "special_tokens_map.json"]
WEIGHTS = "model.safetensors"


def tree_entries(lang3, proxy):
    raw = fpv.fetch_small(HF_TREE % lang3, proxy, limit=16 * 1024 * 1024)
    return {os.path.basename(e.get("path") or ""): e
            for e in json.loads(raw.decode("utf-8"))}


def lfs_href_for(lang3, name, oid, size, proxy):
    body = json.dumps({
        "operation": "download",
        "transfers": ["basic"],
        "objects": [{"oid": oid, "size": size, "name": name}],
    }).encode("utf-8")
    import subprocess
    import tempfile

    request_path = os.path.join(tempfile.gettempdir(), "mms_lfs_batch.json")
    reply_path = os.path.join(tempfile.gettempdir(), "mms_lfs_reply.json")
    with open(request_path, "wb") as handle:
        handle.write(body)
    command = [
        "curl.exe", "-s", "-X", "POST",
        "-H", "Accept: application/vnd.git-lfs+json",
        "-H", "Content-Type: application/vnd.git-lfs+json",
        "-H", "User-Agent: git-lfs/3.4.0",
        "--data-binary", "@" + request_path,
        "-o", reply_path,
        LFS_BATCH % lang3,
    ]
    if proxy:
        command[1:1] = ["--proxy", proxy]
    subprocess.run(command, check=True, timeout=180)
    with open(reply_path, "rb") as handle:
        raw = handle.read()
    if not raw.strip():
        raise RuntimeError("LFS batch returned an empty reply")
    payload = json.loads(raw.decode("utf-8"))
    objects = payload.get("objects") or []
    if not objects:
        raise RuntimeError("LFS batch returned no objects: %s" % payload)
    obj = objects[0]
    if obj.get("error"):
        raise RuntimeError("LFS batch error: %s" % obj["error"])
    href = ((obj.get("actions") or {}).get("download") or {}).get("href")
    if not href:
        raise RuntimeError("LFS batch gave no download action: %s" % obj)
    return href


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("lang3", help="MMS language code, e.g. rus / jpn / kor")
    parser.add_argument("outdir")
    parser.add_argument("--proxy", default=None)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    proxy = args.proxy or fpv.system_proxy()
    outdir = os.path.abspath(args.outdir)
    os.makedirs(outdir, exist_ok=True)
    print("language: %s" % args.lang3)
    print("target  : %s" % outdir)
    print("proxy   : %s" % (proxy or "(none)"))

    entries = tree_entries(args.lang3, proxy)
    if WEIGHTS not in entries:
        raise SystemExit("%s not present in the repository" % WEIGHTS)

    for name in SMALL_FILES:
        if name not in entries:
            continue
        path = os.path.join(outdir, name)
        if os.path.isfile(path) and not args.force:
            continue
        raw = fpv.fetch_small(HF_RAW % (args.lang3, name), proxy)
        with open(path, "wb") as handle:
            handle.write(raw)
    print("config  : ok")

    target = os.path.join(outdir, WEIGHTS)
    lfs = entries[WEIGHTS].get("lfs") or {}
    size = int(lfs.get("size") or entries[WEIGHTS].get("size") or 0)
    oid = lfs.get("oid")
    if not size or not oid:
        raise SystemExit("tree listing lacks oid/size for %s" % WEIGHTS)

    if os.path.isfile(target) and os.path.getsize(target) == size and not args.force:
        print("weights : already present, %.1f MB" % (size / 1048576.0))
        return

    href = lfs_href_for(args.lang3, WEIGHTS, oid, size, proxy)
    print("cdn     : %s" % href.split("?")[0])
    fpv.download(href, target, proxy, expected=size)
    got = os.path.getsize(target)
    if got != size:
        raise SystemExit("size mismatch: %d downloaded, %d expected" % (got, size))
    print("weights : %.1f MB" % (got / 1048576.0))


if __name__ == "__main__":
    main()
