#!/usr/bin/env python3
"""Check that every saved quote in notes/evidence/ appears verbatim at its source URL.

    python scripts/check_quotes.py [--changed-since origin/main] [--json out.json] [--strict]

The claim linter only checks that a quote was saved; this checks that the quote is
real. For each `Source:` block it downloads the URL and looks for each `> quote`
line in the page text (HTML tags stripped, entities decoded, whitespace, curly
quotes and dashes normalised; "..." or "…" in a quote matches any gap, in order).

Verdicts per quote:
  FOUND        the quote is on the page
  NOT_FOUND    the page was read and the quote is not on it          -> fail
  UNREACHABLE  the page could not be fetched or read (HTTP error, PDF without
               pypdf, network): the quote is unverified, not wrong.  -> fail with --strict

--changed-since REF checks only evidence files that differ from REF (the PR check);
without it every evidence file is checked (the weekly report).
Exit code: 0 ok, 1 any NOT_FOUND (or UNREACHABLE with --strict), 2 setup error.
"""
from __future__ import annotations

import argparse
import html
import io
import json
import os
import re
import subprocess
import sys
import unicodedata
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / "notes" / "evidence"
USER_AGENT = "research-quote-check/1 (python-requests)"
SOURCE_RE = re.compile(r"^\s*(?:[-*]\s*)?\**Source:?\**:?\s*<?(https?://\S+?)>?\s*$")
QUOTE_RE = re.compile(r"^\s*>\s?(.*\S)\s*$")
GAP_RE = re.compile(r"\s*(?:\.\.\.|…|\[\s*\.\.\.\s*\]|\[…\])\s*")


@dataclass
class Block:
    file: str
    line: int
    url: str
    quotes: list[str] = field(default_factory=list)


def parse_evidence(files: list[Path], root: Path = ROOT) -> list[Block]:
    """Source blocks with their quotes. Consecutive `>` lines form one quote."""
    blocks: list[Block] = []
    for f in files:
        cur: Block | None = None
        para: list[str] = []

        def flush():
            if cur is not None and para:
                cur.quotes.append(" ".join(para))
            para.clear()

        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            m = SOURCE_RE.match(line)
            if m:
                flush()
                try:
                    shown = f.resolve().relative_to(root).as_posix()
                except ValueError:
                    shown = f.as_posix()
                cur = Block(shown, i, m.group(1).rstrip(".,;"))
                blocks.append(cur)
                continue
            q = QUOTE_RE.match(line)
            if q and cur is not None:
                para.append(q.group(1))
            else:
                flush()
        flush()
    return blocks


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "template"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.depth += 1
        elif tag in ("br", "p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.depth:
            self.depth -= 1

    def handle_data(self, data):
        if not self.depth:
            self.parts.append(data)


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", html.unescape(text))
    for a, b in (("“", '"'), ("”", '"'), ("„", '"'), ("‘", "'"), ("’", "'"),
                 ("–", "-"), ("—", "-"), ("−", "-"), ("­", "")):
        text = text.replace(a, b)
    text = re.sub(r"[*_`]+", "", text)          # markdown emphasis in saved quotes / md pages
    return re.sub(r"\s+", " ", text).strip().casefold()


def page_text(content: bytes, content_type: str) -> str:
    if content[:5] == b"%PDF-" or "pdf" in content_type:
        try:
            from pypdf import PdfReader
        except ImportError as e:
            raise ValueError("PDF source and pypdf is not installed") from e
        return " ".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(content)).pages)
    text = content.decode("utf-8", errors="replace")
    if "html" in content_type or text.lstrip()[:1] == "<":
        p = _Text()
        p.feed(text)
        return " ".join(p.parts)
    return text


def quote_on_page(quote: str, page: str) -> bool:
    """page is already normalised. Gaps marked ... must match in order."""
    pos = 0
    for seg in (normalise(s) for s in GAP_RE.split(quote)):
        if not seg:
            continue
        i = page.find(seg, pos)
        if i < 0:
            return False
        pos = i + len(seg)
    return True


def fetch(url: str) -> tuple[bytes, str]:
    import requests
    r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=60)
    if r.status_code != 200:
        raise ConnectionError(f"HTTP {r.status_code}")
    return r.content, r.headers.get("content-type", "")


def check(blocks: list[Block], fetcher=fetch) -> list[dict]:
    rows, cache = [], {}
    for b in blocks:
        if b.url not in cache:
            try:
                content, ctype = fetcher(b.url)
                cache[b.url] = ("ok", normalise(page_text(content, ctype)))
            except Exception as e:  # noqa: BLE001 - report the reason, never guess
                cache[b.url] = ("err", f"{type(e).__name__}: {e}")
        status, page = cache[b.url]
        if not b.quotes:
            rows.append({**asdict(b), "quote": "", "verdict": "NOT_FOUND", "detail": "no quote saved"})
        for q in b.quotes:
            if status == "err":
                verdict, detail = "UNREACHABLE", page
            elif quote_on_page(q, page):
                verdict, detail = "FOUND", ""
            else:
                verdict, detail = "NOT_FOUND", "page read; quote not in its text"
            rows.append({"file": b.file, "line": b.line, "url": b.url, "quote": q,
                         "verdict": verdict, "detail": detail})
    return rows


def changed_files(ref: str, evidence: Path) -> list[Path]:
    out = subprocess.run(["git", "diff", "--name-only", "--diff-filter=AMR", ref, "--", str(evidence)],
                         cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [ROOT / p for p in out.split() if p.endswith(".md")]


def render(rows: list[dict]) -> str:
    n = {v: sum(r["verdict"] == v for r in rows) for v in ("FOUND", "NOT_FOUND", "UNREACHABLE")}
    lines = ["## Quote check (scripts/check_quotes.py)", "",
             f"{len(rows)} quote(s): {n['FOUND']} found, {n['NOT_FOUND']} not found, "
             f"{n['UNREACHABLE']} unreachable (unverified).", ""]
    if rows:
        lines += ["| evidence | url | quote | verdict | detail |", "|---|---|---|---|---|"]
        for r in rows:
            q = r["quote"] if len(r["quote"]) <= 90 else r["quote"][:87] + "..."
            lines.append(f"| {r['file']}:{r['line']} | {r['url']} | {q.replace('|', '/')} | "
                         f"{r['verdict']} | {r['detail'].replace('|', '/')} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None, fetcher=fetch) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--evidence", type=Path, default=EVIDENCE)
    ap.add_argument("--changed-since", metavar="REF")
    ap.add_argument("--json", type=Path)
    ap.add_argument("--strict", action="store_true", help="UNREACHABLE also fails")
    args = ap.parse_args(argv)
    if args.changed_since:
        files = changed_files(args.changed_since, args.evidence)
    else:
        files = sorted(args.evidence.rglob("*.md")) if args.evidence.exists() else []
    rows = check(parse_evidence(files), fetcher)
    text = render(rows)
    print(text, end="")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text)
    if args.json:
        args.json.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    bad = {"NOT_FOUND"} | ({"UNREACHABLE"} if args.strict else set())
    return 1 if any(r["verdict"] in bad for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
