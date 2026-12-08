#!/usr/bin/env python3
"""HUMAN STEP: promote a reviewed payload from data/incoming/ to data/raw/ and pin it.

    python scripts/promote_incoming.py data/incoming/<source>/<SERIES_ID>/<file> [--pin]
    python scripts/promote_incoming.py --all-latest --pin --verified   # promote-vintage workflow

Moves the payload (and its .meta.json) to data/raw/<source>/<SERIES_ID>/<vintage>.<ext>,
rebuilds data/raw/MANIFEST.sha256, and prints the vintage + sha256 to pin in
data/series.toml. With --pin it writes them into data/series.toml itself.
Refuses to overwrite an existing raw file: a vintage, once promoted, never changes.
If that raw file already holds the same bytes, the series is skipped and logged
(e.g. a payload re-fetched after its vintage was promoted). Different bytes are a
CONFLICT: nothing is overwritten, an error is printed and the run exits 1.

Claude must not run this (data/raw/ is read-only for Claude). In the browser, the
`promote-vintage` PR label runs it in GitHub Actions; adding that label is the
human sign-off on the new vintage.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from datalayer.registry import REGISTRY, get  # noqa: E402
from datalayer.store import sha256_file  # noqa: E402


def pin(series_id: str, vintage: str, digest: str, registry: Path = REGISTRY,
        verified: bool = False) -> None:
    text = registry.read_text(encoding="utf-8")
    m = re.search(rf"^\[series\.{re.escape(series_id)}\]\n(.*?)(?=^\[|\Z)", text, re.S | re.M)
    if not m:
        raise SystemExit(f"{series_id} not found in {registry}")
    block = m.group(1)
    block = re.sub(r'^vintage = ".*"$', f'vintage = "{vintage}"', block, flags=re.M)
    block = re.sub(r'^sha256 = ".*"$', f'sha256 = "{digest}"', block, flags=re.M)
    if verified:
        block = re.sub(r"^verified = (true|false)$", "verified = true", block, flags=re.M)
    registry.write_text(text[:m.start(1)] + block + text[m.end(1):], encoding="utf-8")


def latest_incoming(root: Path = ROOT) -> list[Path]:
    """Newest payload per series in data/incoming/ (names sort by vintage, then time)."""
    out = []
    for d in sorted((root / "data" / "incoming").glob("*/*")):
        files = sorted(p for p in d.iterdir()
                       if p.is_file() and not p.name.endswith(".meta.json"))
        if files:
            out.append(files[-1])
    return out


def promote(src: Path, do_pin: bool, verified: bool) -> int:
    src = src.resolve()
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
        rel = lambda q: q.relative_to(ROOT) if q.is_relative_to(ROOT) else q
        if sha256_file(dest) == digest:
            print(f"skip {series.id}: {rel(dest)} already holds these exact bytes "
                  f"(sha256 {digest[:12]}); nothing to promote")
            return 0
        # Different bytes for an already-promoted vintage: never overwrite, fail loudly.
        msg = (f"CONFLICT {series.id}: {rel(dest)} is already promoted with different bytes; "
               f"a promoted vintage is immutable. Drop the incoming payload: "
               f"git rm {rel(src)} {rel(meta_path)}")
        print(msg, file=sys.stderr)
        if os.environ.get("GITHUB_ACTIONS"):
            print(f"::error title=promoted vintage conflict::{msg}")
        return 1
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), dest)
    shutil.move(str(meta_path), str(dest) + ".meta.json")
    if do_pin:
        pin(series.id, meta["vintage"], digest, verified=verified)
        print(f"pinned {series.id}: vintage={meta['vintage']} sha256={digest}"
              + (" verified=true" if verified else ""))
    else:
        print(f'[series.{series.id}]\nvintage = "{meta["vintage"]}"\nsha256 = "{digest}"')
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("file", type=Path, nargs="?")
    ap.add_argument("--all-latest", action="store_true",
                    help="promote the newest incoming payload of every series")
    ap.add_argument("--pin", action="store_true", help="write vintage + sha256 into series.toml")
    ap.add_argument("--verified", action="store_true", help="with --pin: also set verified = true")
    args = ap.parse_args()
    files = latest_incoming() if args.all_latest else [args.file] if args.file else []
    if not files:
        print("nothing to promote", file=sys.stderr)
        return 0 if args.all_latest else 2
    worst = 0
    for f in files:
        worst = max(worst, promote(f, args.pin, args.verified))
    subprocess.run([sys.executable, str(ROOT / "scripts" / "update_raw_manifest.py")], check=True)
    if not args.verified:
        print("Review the data and set verified = true once the request is confirmed correct.")
    return worst


if __name__ == "__main__":
    sys.exit(main())
