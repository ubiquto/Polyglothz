"""Download one Piper voice (ONNX + JSON) into a local folder.

Why a script instead of a plain curl: github releases and the HuggingFace CDN
are unreachable from this machine, so every voice comes through the gitcode LFS
mirror. The signed CDN link it hands back expires in about ten minutes, so the
batch request and the download must happen in the same run.

Usage:
  python scripts/fetch_piper_voice.py zh/zh_CN/huayan/medium models/piper-zh
  python scripts/fetch_piper_voice.py en/en_US/lessac/high models/piper-en
  python scripts/fetch_piper_voice.py kk/kk_KZ/issai/high models/piper-kk

The voice id (see voices.json in the Piper repo) looks like
  <lang>/<lang_REGION>/<name>/<quality>
and the file names inside are "<lang>_<REGION>-<name>-<quality>.onnx[.json]".
"""

import argparse
import hashlib
import json
import os
import sys
import urllib.parse
import urllib.request

HF_RAW = "https://huggingface.co/rhasspy/piper-voices/raw/main/"
HF_TREE = "https://huggingface.co/api/models/rhasspy/piper-voices/tree/main/"
LFS_BATCH = "https://gitcode.com/hf_mirrors/rhasspy/piper-voices.git/info/lfs/objects/batch"
LFS_ACCEPT = "application/vnd.git-lfs+json"


def system_proxy():
    """Pick the proxy Windows is actually using right now."""
    for key in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
        value = os.environ.get(key)
        if value:
            return value
    try:
        import winreg

        path = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as handle:
            enable, _ = winreg.QueryValueEx(handle, "ProxyEnable")
            server, _ = winreg.QueryValueEx(handle, "ProxyServer")
        if enable and server:
            if "=" in server:
                parts = dict(p.split("=", 1) for p in server.split(";") if "=" in p)
                server = parts.get("https") or parts.get("http") or ""
            if server:
                return server if "://" in server else "http://" + server
    except Exception:
        pass
    return None


def opener(proxy):
    handlers = []
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    return urllib.request.build_opener(*handlers)


def fetch_small(url, proxy, limit=4 * 1024 * 1024):
    request = urllib.request.Request(url, headers={"User-Agent": "piper-voice-fetch/1.0"})
    with opener(proxy).open(request, timeout=120) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise RuntimeError("unexpectedly large file at %s" % url)
    return data


def lfs_identity(voice, filename, proxy):
    """Read oid and size from the HuggingFace tree listing for one voice folder."""
    url = HF_TREE + voice + "?recursive=false"
    payload = json.loads(fetch_small(url, proxy, limit=8 * 1024 * 1024).decode("utf-8"))
    for entry in payload:
        # The listing is recursive from the repo root, so match on the file name.
        if os.path.basename(entry.get("path") or "") != filename:
            continue
        lfs = entry.get("lfs") or {}
        size = int(lfs.get("size") or entry.get("size") or 0)
        oid = lfs.get("oid")
        if not size:
            raise RuntimeError("tree listing has no size for %s" % filename)
        # The mirror keys objects by sha256. When HF does not expose the oid we
        # fall back to a zero oid, which the mirror tolerates for downloads.
        return (oid or ("0" * 64)), size
    raise RuntimeError("%s not listed under %s" % (filename, voice))


def lfs_href(name, oid, size, proxy):
    """Ask the gitcode mirror for a signed download link for one LFS object.

    The POST goes through curl on purpose: the local proxy breaks urllib's
    chunked response reader on this endpoint (IncompleteRead), while curl
    handles the same reply fine.
    """
    body = json.dumps({
        "operation": "download",
        "transfers": ["basic"],
        "objects": [{"oid": oid, "size": size, "name": name}],
    }).encode("utf-8")
    import subprocess
    import tempfile

    request_path = os.path.join(tempfile.gettempdir(), "piper_lfs_batch.json")
    reply_path = os.path.join(tempfile.gettempdir(), "piper_lfs_reply.json")
    with open(request_path, "wb") as handle:
        handle.write(body)
    command = [
        "curl.exe", "-s", "-X", "POST",
        "-H", "Accept: " + LFS_ACCEPT,
        "-H", "Content-Type: " + LFS_ACCEPT,
        "-H", "User-Agent: git-lfs/3.4.0",
        "--data-binary", "@" + request_path,
        "-o", reply_path,
        LFS_BATCH,
    ]
    if proxy:
        command[1:1] = ["--proxy", proxy]
    subprocess.run(command, check=True, timeout=120)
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
    actions = obj.get("actions") or {}
    href = (actions.get("download") or {}).get("href")
    if not href:
        raise RuntimeError("LFS batch gave no download action: %s" % obj)
    return href


def download(href, target, proxy, expected=0, chunk=8 * 1024 * 1024):
    """Fetch the signed CDN link in ranged chunks.

    A single 60 MB stream dies part-way through on this connection, so each
    chunk is requested separately (resumable, and a retry only costs 8 MB).
    """
    import subprocess

    pieces = []
    offset = 0
    index = 0
    while not expected or offset < expected:
        end = offset + chunk - 1
        if expected:
            end = min(end, expected - 1)
        part = "%s.part%d" % (target, index)
        command = [
            "curl.exe", "-s", "-L", "--fail",
            "--retry", "8", "--retry-delay", "2", "--retry-all-errors",
            "--range", "%d-%d" % (offset, end),
            "-o", part, href,
        ]
        if proxy:
            command[1:1] = ["--proxy", proxy]
        subprocess.run(command, timeout=900)
        got = os.path.getsize(part) if os.path.isfile(part) else 0
        want = end - offset + 1
        if got != want:
            raise RuntimeError("chunk %d-%d returned %d bytes" % (offset, end, got))
        pieces.append(part)
        offset += got
        index += 1
        print("  %6.1f MB" % (offset / 1048576.0))

    with open(target, "wb") as out:
        for part in pieces:
            with open(part, "rb") as handle:
                while True:
                    block = handle.read(1024 * 1024)
                    if not block:
                        break
                    out.write(block)
    for part in pieces:
        try:
            os.remove(part)
        except OSError:
            pass
    total = os.path.getsize(target)
    if expected and expected != total:
        raise RuntimeError("truncated download: %d of %d bytes" % (total, expected))
    return total


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("voice", help="e.g. zh/zh_CN/huayan/medium")
    parser.add_argument("outdir", help="folder that will hold the .onnx and .onnx.json")
    parser.add_argument("--proxy", default=None)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    parts = args.voice.strip("/").split("/")
    if len(parts) != 4:
        raise SystemExit("voice id must look like lang/lang_REGION/name/quality")
    lang, region, name, quality = parts
    # region already carries the language ("zh_CN"), so the stem is
    # "<lang_REGION>-<name>-<quality>".
    stem = "%s-%s-%s" % (region, name, quality)
    outdir = os.path.abspath(args.outdir)
    os.makedirs(outdir, exist_ok=True)
    onnx = os.path.join(outdir, stem + ".onnx")
    conf = onnx + ".json"
    proxy = args.proxy or system_proxy()
    print("voice   : %s" % args.voice)
    print("target  : %s" % onnx)
    print("proxy   : %s" % (proxy or "(none)"))

    if os.path.isfile(conf) and not args.force:
        print("config  : already present")
    else:
        raw = fetch_small(HF_RAW + args.voice + "/" + stem + ".onnx.json", proxy)
        with open(conf, "wb") as handle:
            handle.write(raw)
        meta = json.loads(raw.decode("utf-8"))
        print("config  : %d bytes, sample_rate=%s" % (len(raw), meta.get("audio", {}).get("sample_rate")))

    if os.path.isfile(onnx) and not args.force:
        print("onnx    : already present, %.1f MB" % (os.path.getsize(onnx) / 1048576.0))
        return

    # The batch endpoint matches objects by oid and size, so read both from the
    # HuggingFace tree listing instead of guessing.
    oid, size = lfs_identity(args.voice, stem + ".onnx", proxy)
    href = lfs_href(stem + ".onnx", oid, size, proxy)
    print("cdn     : %s" % href.split("?")[0])
    download(href, onnx, proxy, expected=size)
    got = os.path.getsize(onnx)
    if got != size:
        raise SystemExit("size mismatch: %d downloaded, %d expected" % (got, size))
    print("onnx    : %.1f MB" % (got / 1048576.0))


if __name__ == "__main__":
    main()
