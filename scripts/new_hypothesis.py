#!/usr/bin/env python3
"""Register a hypothesis: write hypotheses/H-NNNN-<slug>.md from templates/hypothesis.md.

    python scripts/new_hypothesis.py "<title>" [--family <name>] [--slug short-name]

Fill in the frozen fields, then open a PR with this file only (no analysis code, no
results). Once it is merged to main the hypothesis is registered, and a second PR may
add analysis/H-NNNN.py. See docs/forecasting.md, part 1.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "templates" / "hypothesis.md"
ID_RE = re.compile(r"^H-(\d{4})")


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:50] or "hypothesis"


def next_id(folder: Path) -> str:
    nums = [int(m.group(1)) for p in folder.glob("H-*.md") if (m := ID_RE.match(p.name))]
    return f"H-{max(nums, default=0) + 1:04d}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("title")
    ap.add_argument("--family", default="default")
    ap.add_argument("--slug")
    ap.add_argument("--dir", type=Path, default=ROOT / "hypotheses")
    args = ap.parse_args(argv)
    args.dir.mkdir(parents=True, exist_ok=True)
    hid = next_id(args.dir)
    path = args.dir / f"{hid}-{args.slug or slugify(args.title)}.md"
    if path.exists():
        print(f"{path} exists", file=sys.stderr)
        return 1
    text = TEMPLATE.read_text(encoding="utf-8")
    for k, v in {"id": hid, "title": args.title.replace('"', "'"), "family": args.family,
                 "created": dt.date.today().isoformat()}.items():
        text = text.replace("{" + k + "}", v)
    path.write_text(text, encoding="utf-8")
    print(f"new_hypothesis: wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
