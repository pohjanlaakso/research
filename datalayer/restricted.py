"""Download pinned restricted files (source `restricted`) into data/restricted/<ID>/.

    python -m datalayer.restricted BDI_MACROBOND_D [MORE_IDS ...]
    python -m datalayer.restricted --all

Each file is checked against the sha256 pinned in data/series.toml before it is kept; a
mismatch keeps nothing and exits 1. data/restricted/ is git-ignored: the values never
enter this public repository. See datalayer/sources/restricted.py.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from . import sources
from .registry import ROOT, Series, load_registry
from .store import sha256_bytes


def token() -> str | None:
    for env in sources.module("restricted").TOKEN_ENVS:
        if os.environ.get(env):
            return os.environ[env]
    try:  # a session with the gh CLI signed in
        out = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=20)
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def pull(series: Series, root: Path = ROOT) -> str:
    """Download and check one restricted series' pinned file; returns a status line."""
    if os.environ.get("GITHUB_ACTIONS") == "true":
        return f"FAILED    {series.id}: restricted series are read in sessions only, not in CI (CLAUDE.md)"
    if series.source != "restricted":
        return f"SKIPPED   {series.id}: not a restricted series"
    if not series.pinned:
        return f"SKIPPED   {series.id}: nothing pinned"
    try:
        ext = sources.module("restricted").ext_of(series)
    except ValueError as e:
        return f"FAILED    {series.id}: {e}"
    path = series.raw_dir(root) / f"{series.vintage}.{ext}"
    if path.exists() and sha256_bytes(path.read_bytes()) == series.sha256:
        return f"OK        {series.id}: {path.relative_to(root)} already present"
    tok = token()
    if not tok:
        return f"FAILED    {series.id}: no token with read access to the private repository"
    from .fetch import send
    req = sources.module("restricted").build(series)
    req.headers["Authorization"] = f"Bearer {tok}"
    try:
        resp = send(req)
    except ConnectionError as e:
        return f"FAILED    {series.id}: unreachable: {e}"
    if resp.status_code != 200:
        return f"FAILED    {series.id}: HTTP {resp.status_code}"
    got = sha256_bytes(resp.content)
    if got != series.sha256:
        return f"FAILED    {series.id}: sha256 {got} differs from the pinned {series.sha256}; nothing kept"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".partial-{path.name}"   # not matched by load's "<vintage>.*" glob
    tmp.write_bytes(resp.content)
    tmp.replace(path)          # atomic: no partial file under the pinned name
    return f"OK        {series.id}: wrote {path.relative_to(root)}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args(argv)
    reg = load_registry()
    ids = [i for i, s in reg.items() if s.source == "restricted"] if args.all else args.ids
    unknown = [i for i in ids if i not in reg]
    if unknown:
        print(f"unknown series: {unknown}", file=sys.stderr)
        return 2
    lines = [pull(reg[i]) for i in ids]
    print("\n".join(lines) or "no restricted series")
    return 1 if any(x.startswith("FAILED") for x in lines) else 0


if __name__ == "__main__":
    sys.exit(main())
