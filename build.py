"""Builds the Blender extension repository into ./dist.

For every folder in ./addons that contains blender_manifest.toml:
  - packs it into dist/<id>-<version>.zip
  - adds an entry to dist/index.json (same format as `blender --command extension server-generate`)

Run locally:  python3 build.py
On GitHub this runs automatically on every push and the result is published to GitHub Pages.
"""

import hashlib
import json
import os
import shutil
import tomllib
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
ADDONS = os.path.join(ROOT, "addons")
DIST = os.path.join(ROOT, "dist")

SKIP_DIRS = {"__pycache__", ".git"}
SKIP_EXT = {".pyc", ".blend1"}
SKIP_FILES = {".DS_Store"}

# manifest keys copied to index.json (in this order), if present
KEYS = ["schema_version", "id", "name", "tagline", "version", "type", "maintainer", "license",
        "blender_version_min", "blender_version_max", "website", "permissions", "platforms", "tags"]


def build_one(src):
    with open(os.path.join(src, "blender_manifest.toml"), "rb") as f:
        m = tomllib.load(f)
    name = f"{m['id']}-{m['version']}.zip"
    path = os.path.join(DIST, name)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for dirpath, dirnames, filenames in os.walk(src):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for fn in sorted(filenames):
                if fn in SKIP_FILES or os.path.splitext(fn)[1] in SKIP_EXT:
                    continue
                full = os.path.join(dirpath, fn)
                z.write(full, os.path.relpath(full, src))
    with open(path, "rb") as f:
        data = f.read()
    entry = {k: m[k] for k in KEYS if k in m}
    entry["archive_url"] = "./" + name
    entry["archive_size"] = len(data)
    entry["archive_hash"] = "sha256:" + hashlib.sha256(data).hexdigest()
    print(f"built {name} ({len(data)} bytes)")
    return entry


def main():
    shutil.rmtree(DIST, ignore_errors=True)
    os.makedirs(DIST)
    entries = []
    for d in sorted(os.listdir(ADDONS)):
        src = os.path.join(ADDONS, d)
        if os.path.isfile(os.path.join(src, "blender_manifest.toml")):
            entries.append(build_one(src))
    index = {"version": "v1", "blocklist": [], "data": entries}
    with open(os.path.join(DIST, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, indent=2, ensure_ascii=False)
    print(f"index.json: {len(entries)} extension(s)")


if __name__ == "__main__":
    main()
