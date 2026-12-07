#!/usr/bin/env python3
"""Rebuild data/raw/MANIFEST.sha256 from the files in data/raw/.

Human-only step: Claude is denied writes to data/raw/, so promoting a new raw
file (and refreshing this manifest) happens outside the agent and is reviewed
in the pull request. tests/test_raw_data_integrity.py fails if any raw file
changes, appears or disappears without the manifest being updated.
"""
import hashlib
import sys
from pathlib import Path

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
MANIFEST = RAW / "MANIFEST.sha256"
SKIP = {"MANIFEST.sha256", ".gitkeep", "README.md"}


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def current() -> dict[str, str]:
    return {
        p.relative_to(RAW).as_posix(): digest(p)
        for p in sorted(RAW.rglob("*"))
        if p.is_file() and p.name not in SKIP
    }


def main() -> int:
    lines = [f"{h}  {name}" for name, h in current().items()]
    MANIFEST.write_text("".join(l + "\n" for l in lines), encoding="utf-8")
    print(f"wrote {MANIFEST} with {len(lines)} file(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
