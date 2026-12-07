#!/usr/bin/env python3
"""Start a research note from templates/note.md.

    python scripts/new_note.py "Finnish goods exports after the tariff change" \
        --question "How did ... change?" [--author NAME] [--slug short-name]

Writes notes/<YYYY-MM-DD>-<slug>.md and refuses to overwrite.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "templates" / "note.md"


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "note"


def render(title: str, question: str, author: str, created: str) -> str:
    text = TEMPLATE.read_text(encoding="utf-8")
    for k, v in {"title": title, "question": question, "author": author, "created": created}.items():
        text = text.replace("{" + k + "}", v)
    return text


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("title")
    ap.add_argument("--question", default="")
    ap.add_argument("--author", default="")
    ap.add_argument("--slug")
    ap.add_argument("--notes-dir", type=Path, default=ROOT / "notes")
    args = ap.parse_args(argv)
    today = dt.date.today().isoformat()
    path = args.notes_dir / f"{today}-{args.slug or slugify(args.title)}.md"
    if path.exists():
        print(f"{path} exists", file=sys.stderr)
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(args.title, args.question or args.title, args.author, today),
                    encoding="utf-8")
    print(f"new_note: wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
