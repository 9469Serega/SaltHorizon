"""Download Poly Haven models (all CC0) as glTF into Intermediate/Downloads/PolyHaven/<id>/ and record them.

Usage:
    python -I tools/assets/fetch_polyhaven.py <id> [<id> ...] [--res 2k]

Writes Intermediate/Downloads/PolyHaven/<id>/<id>_<res>.gltf (+ .bin, textures) and appends/updates
tools/assets/polyhaven_manifest.json: id, name, authors, license, url. The models are converted for Unreal
with tools/blender/ue/ue_export.py convert (one baked texture set); the credits come from the manifest
(Docs/CREDITS.md, Content/SaltHorizon/Data/Credits.json).
"""
import argparse
import hashlib
import json
import os
import sys
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "Intermediate", "Downloads", "PolyHaven")
MANIFEST = os.path.join(ROOT, "tools", "assets", "polyhaven_manifest.json")
UA = {"User-Agent": "SaltHorizonAssetFetch/1.0"}
ALLOWED_HOST = "https://dl.polyhaven.org/"


def get_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return json.load(r)


def download(url, path, md5=None):
    if not url.startswith(ALLOWED_HOST):
        raise RuntimeError(f"unexpected host: {url}")
    if os.path.exists(path) and md5:
        with open(path, "rb") as f:
            if hashlib.md5(f.read()).hexdigest() == md5:
                return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r:
        data = r.read()
    if md5 and hashlib.md5(data).hexdigest() != md5:
        raise RuntimeError(f"md5 mismatch: {url}")
    with open(path, "wb") as f:
        f.write(data)


def safe_join(base, rel):
    path = os.path.normpath(os.path.join(base, rel))
    if not path.startswith(os.path.normpath(base) + os.sep):
        raise RuntimeError(f"path escapes the folder: {rel}")
    return path


def fetch(asset_id, res):
    info = get_json(f"https://api.polyhaven.com/info/{asset_id}")
    files = get_json(f"https://api.polyhaven.com/files/{asset_id}")
    gltf = files["gltf"][res]["gltf"]
    folder = os.path.join(OUT, asset_id)
    main = safe_join(folder, os.path.basename(gltf["url"]))
    download(gltf["url"], main, gltf.get("md5"))
    for rel, inc in gltf.get("include", {}).items():
        download(inc["url"], safe_join(folder, rel), inc.get("md5"))
    return {
        "id": asset_id,
        "name": info.get("name", asset_id),
        "authors": sorted(info.get("authors", {}).keys()),
        "license": "CC0",
        "url": f"https://polyhaven.com/a/{asset_id}",
        "gltf": os.path.relpath(main, ROOT).replace("\\", "/"),
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("ids", nargs="+")
    p.add_argument("--res", default="2k")
    a = p.parse_args()
    manifest = {}
    if os.path.exists(MANIFEST):
        with open(MANIFEST, encoding="utf-8") as f:
            manifest = {m["id"]: m for m in json.load(f)}
    for asset_id in a.ids:
        try:
            m = fetch(asset_id, a.res)
        except Exception as e:  # keep going, report at the end
            print(f"FAIL {asset_id}: {e}")
            continue
        manifest[asset_id] = m
        print(f"OK {asset_id}: {m['name']} by {', '.join(m['authors'])} -> {m['gltf']}")
    with open(MANIFEST, "w", encoding="utf-8", newline="\n") as f:
        json.dump(sorted(manifest.values(), key=lambda m: m["id"]), f, ensure_ascii=False, indent=1)
        f.write("\n")


if __name__ == "__main__":
    sys.exit(main())
