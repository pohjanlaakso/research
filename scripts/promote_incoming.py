#!/usr/bin/env python3
"""HUMAN STEP: promote a reviewed payload from data/incoming/ to data/raw/ and pin it.

    python scripts/promote_incoming.py data/incoming/<source>/<SERIES_ID>/<file> [--pin]

Moves the payload (and its .meta.json) to data/raw/<source>/<SERIES_ID>/<vintage>.<ext>,
rebuilds data/raw/MANIFEST.sha256, and prints the vintage + sha256 to pin in
data/series.toml. With --pin it writes them into data/series.toml itself.
Refuses to overwrite an existing raw file: a vintage, once promoted, never changes.

Claude must not run this (data/raw/ is read-only for Claude); the PR that adds the
raw file and the registry change is where a human signs off on the new vintage.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from datalayer.registry import REGISTRY, get  # noqa: E402
from datalayer.store import sha256_file  # noqa: E402


def pin(series_id: str, vintage: str, digest: str, registry: Path = REGISTRY) -> None:
    text = registry.read_text(encoding="utf-8")
    m = re.search(rf"^\[series\.{re.escape(series_id)}\]\n(.*?)(?=^\[|\Z)", text, re.S | re.M)
    if not m:
        raise SystemExit(f"{series_id} not found in {registry}")
    block = m.group(1)
    block = re.sub(r'^vintage = ".*"$', f'vintage = "{vintage}"', block, flags=re.M)
    block = re.sub(r'^sha256 = ".*"$', f'sha256 = "{digest}"', block, flags=re.M)
    registry.write_text(text[:m.start(1)] + block + text[m.end(1):], encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("file", type=Path)
    ap.add_argument("--pin", action="store_true", help="write vintage + sha256 into series.toml")
    args = ap.parse_args()

    src = args.file.resolve()
    meta_path = Path(str(src) + ".meta.json")
    if not src.exists() or not meta_path.exists():
        print(f"need {src} and {meta_path}", file=sys.stderr)
        return 2
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    series = get(meta["series_id"])
    digest = sha256_file(src)
    if digest != meta["sha256"]:
        print(f"{src}: sha256 {digest} differs from fetch record {meta['sha256']}", file=sys.stderr)
        return 1
    dest = series.raw_dir(ROOT) / f"{meta['vintage']}{src.suffix}"
    if dest.exists():
        print(f"{dest} already exists; a promoted vintage is immutable", file=sys.stderr)
        return 1
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), dest)
    shutil.move(str(meta_path), str(dest) + ".meta.json")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "update_raw_manifest.py")], check=True)
    if args.pin:
        pin(series.id, meta["vintage"], digest)
        print(f"pinned {series.id}: vintage={meta['vintage']} sha256={digest}")
    else:
        print(f'[series.{series.id}]\nvintage = "{meta["vintage"]}"\nsha256 = "{digest}"')
    print("Review the data and set verified = true once the request is confirmed correct.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
