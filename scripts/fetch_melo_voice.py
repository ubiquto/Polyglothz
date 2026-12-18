"""Download a Hugging Face repo from the gitcode LFS mirror, offline-friendly.

The MeloTTS Korean voice needs two repos: the voice checkpoint itself and the
Korean BERT its text front-end embeds. Both are LFS-heavy, and on this network a
single big stream dies part-way, so every file is fetched in 8 MB ranges.

  python scripts/fetch_melo_voice.py models\melo-ko --proxy 127.0.0.1:59149
  python scripts/fetch_melo_voice.py models\bert-kor --proxy 127.0.0.1:59149 ^
      --repo kykim/bert-kor-base --include vocab.txt tokenizer_config.json ^
      config.json pytorch_model.bin
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import fetch_piper_voice as fpv  # noqa: E402

DEFAULT_REPO = "myshell-ai/MeloTTS-Korean"


def tree(repo, proxy):
    url = "https://huggingface.co/api/models/%s/tree/main" % repo
    raw = fpv.fetch_small(url, proxy, limit=8 * 1024 * 1024)
    return json.loads(raw.decode("utf-8"))


def lfs_href(repo, proxy, name, oid, size):
    import tempfile

    batch = "https://gitcode.com/hf_mirrors/%s.git/info/lfs/objects/batch" % repo
    body = json.dumps({
        "operation": "download",
        "transfers": ["basic"],
        "objects": [{"oid": oid, "size": size, "name": name}],
    }).encode("utf-8")
    request_path = os.path.join(tempfile.gettempdir(), "hf_batch.json")
    reply_path = os.path.join(tempfile.gettempdir(), "hf_reply.json")
    with open(request_path, "wb") as handle:
        handle.write(body)
    command = [
        "curl.exe", "-s", "-X", "POST",
        "-H", "Accept: application/vnd.git-lfs+json",
        "-H", "Content-Type: application/vnd.git-lfs+json",
        "-H", "User-Agent: git-lfs/3.4.0",
        "--data-binary", "@" + request_path,
        "-o", reply_path,
        batch,
    ]
    if proxy:
        command[1:1] = ["--proxy", proxy]
    subprocess.run(command, check=True, timeout=180)
    with open(reply_path, "rb") as handle:
        payload = json.loads(handle.read().decode("utf-8"))
    objects = payload.get("objects") or []
    if not objects:
        raise RuntimeError("LFS batch returned nothing: %s" % payload)
    obj = objects[0]
    if obj.get("error"):
        raise RuntimeError("LFS error: %s" % obj["error"])
    href = ((obj.get("actions") or {}).get("download") or {}).get("href")
    if not href:
        raise RuntimeError("no download action: %s" % obj)
    return href


def curl_get(url, path, proxy):
    command = ["curl.exe", "-L", "-sS", "--fail", "-o", path, url]
    if proxy:
        command[1:1] = ["--proxy", proxy]
    subprocess.run(command, check=True, timeout=1800)


def urllib_download(url, path, proxy, expected=0, chunk=2 * 1024 * 1024):
    """Ranged download over urllib.

    curl fails TLS against the proxy for huggingface.co/resolve, urllib does not,
    so the big weights go this way. Each range is its own request and a short or
    reset read is retried from where the previous one stopped.
    """
    import http.client
    import time
    import urllib.request

    handlers = []
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    opener = urllib.request.build_opener(*handlers)
    partial = path + ".part"
    offset = os.path.getsize(partial) if os.path.isfile(partial) else 0
    if not offset and os.path.isfile(path) and (not expected or os.path.getsize(path) == expected):
        return
    with open(partial, "ab") as handle:
        while not expected or offset < expected:
            end = offset + chunk - 1
            if expected:
                end = min(end, expected - 1)
            data = b""
            for _attempt in range(6):
                try:
                    request = urllib.request.Request(
                        url, headers={"Range": "bytes=%d-%d" % (offset, end)}
                    )
                    with opener.open(request, timeout=90) as response:
                        data = response.read()
                    break
                except http.client.IncompleteRead as error:
                    data = error.partial
                    if data:
                        break
                except Exception:
                    time.sleep(1.5)
            if not data:
                break
            handle.write(data)
            handle.flush()
            offset += len(data)
            print("  %6.1f MB" % (offset / 1048576.0))
    if expected and offset != expected:
        raise RuntimeError("size mismatch: got %d want %d" % (offset, expected))
    os.replace(partial, path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("outdir")
    parser.add_argument("--proxy", default=None)
    parser.add_argument("--repo", default=DEFAULT_REPO)
    parser.add_argument("--include", nargs="*", default=None)
    args = parser.parse_args()

    os.makedirs(args.outdir, exist_ok=True)
    entries = tree(args.repo, args.proxy)
    wanted = set(args.include) if args.include else None
    for entry in entries:
        if entry.get("type") != "file":
            continue
        name = os.path.basename(entry.get("path") or "")
        if wanted is not None and name not in wanted:
            continue
        target = os.path.join(args.outdir, name)
        lfs = entry.get("lfs") or {}
        size = entry.get("size") or lfs.get("size") or 0
        print("%-24s %9.1f MB %s" % (name, size / 1048576.0, "lfs" if lfs else "small"))
        if os.path.isfile(target) and os.path.getsize(target) == size:
            print("  already there")
            continue
        if lfs:
            try:
                href = lfs_href(args.repo, args.proxy, name, lfs["oid"], lfs["size"])
                fpv.download(href, target, args.proxy, expected=size)
            except Exception as error:  # mirror refuses unknown repos
                print("  mirror failed (%s), falling back to huggingface" % str(error)[:60])
                raw = "https://huggingface.co/%s/resolve/main/%s" % (args.repo, entry["path"])
                urllib_download(raw, target, args.proxy, expected=size)
        else:
            raw = "https://huggingface.co/%s/raw/main/%s" % (args.repo, entry["path"])
            curl_get(raw, target, args.proxy)
        print("  saved %.1f MB" % (os.path.getsize(target) / 1048576.0))


if __name__ == "__main__":
    main()
