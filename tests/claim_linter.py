#!/usr/bin/env python3
"""Claim linter: every number in a research note must match a computed artifact,
and every cited URL must have a saved verbatim quote in notes/evidence/.

Usage:
    python tests/claim_linter.py notes/ [--results results/results.json]
                                       [--evidence notes/evidence] [--rel-tol 0.001]

Exit codes: 0 = all claims backed, 1 = unbacked claims found, 2 = setup/schema error.

What is checked
---------------
* Numbers: every number in the rendered prose of each ``*.md`` note (fenced code,
  inline code, URLs, link targets, HTML comments, list markers and heading
  numbers are stripped first) must match a ``value`` in the results file. A prose
  number written with ``d`` decimals matches value ``v`` when it is ``v`` rounded
  to ``d`` decimals, or within ``rel_tol`` of ``v``. Signs are ignored (prose often
  says "fell 0.4%"), and scale words (thousand, million, bn, ...) are applied.
  Numbers glued to letters on the left (Q3, G7, HS6) are identifiers, not claims.
* Dates: a bare year (1800-2100) or ISO date must appear in the ``period`` or
  ``vintage`` of some result, or equal a result value.
* Citations: every http(s) URL in a note must appear as ``Source: <url>`` in a file
  under the evidence directory, with ``Retrieved: YYYY-MM-DD`` and at least one
  ``> verbatim quote`` line.
* Results schema: each result needs value, series_id, vintage, units, transform
  and produced_by (a path to the code that computed it, which must exist).
  Optional ``kind``: "observed" (published data or a mechanical transform of it)
  or "model" (estimated, forecast, simulated).
* Labels: every claim outside a heading must sit after a label in the same block
  (paragraph, list item, or table with its caption line). A label covers the text
  after it up to the next label or the end of the block:
      [OBS]    observed data          -> numbers must not come from a "model" result
      [MODEL]  model output
      [INTERP] interpretation         -> may restate backed numbers, adds none
  Unlabelled claims are UNLABELLED; an [OBS] number backed only by a model
  result is MISLABELLED. YAML front matter is not prose and is skipped.

There is deliberately no inline "ignore" escape hatch.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
REQUIRED_FIELDS = ("value", "series_id", "vintage", "units", "transform", "produced_by")

SCALE_WORDS = {
    "thousand": 1e3, "k": 1e3,
    "million": 1e6, "mn": 1e6, "m": 1e6,
    "billion": 1e9, "bn": 1e9,
    "trillion": 1e12, "tn": 1e12,
}

LABELS = ("OBS", "MODEL", "INTERP")
LABEL_RE = re.compile(r"\[(OBS|MODEL|INTERP)\]")
FRONT_MATTER_RE = re.compile(r"\A---\n.*?\n---[ \t]*$", re.S | re.M)
BLOCK_START_RE = re.compile(r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]+|^[ \t]*#", re.M)
HEADING_LINE_RE = re.compile(r"^[ \t]{0,3}#{1,6}[ \t]", re.M)
FENCE_RE = re.compile(r"^(```|~~~).*?^\1[^\n]*$", re.S | re.M)
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
LINK_TARGET_RE = re.compile(r"\]\([^)]*\)")
URL_RE = re.compile(r"https?://[^\s<>()\[\]`\"']+")
FOOTNOTE_RE = re.compile(r"\[\^[^\]]*\]")
LIST_MARKER_RE = re.compile(r"^(\s*)\d+[.)](?=\s)", re.M)
HEADING_NUMBER_RE = re.compile(r"^(\s*#+\s*)\d+(?:\.\d+)*\.?(?=\s)", re.M)
ISO_DATE_RE = re.compile(r"(?<![\w.])(\d{4}-\d{2}(?:-\d{2})?)(?![\w])")
NUMBER_RE = re.compile(
    r"(?<![\w.])(?P<sign>[-−+]?)"
    r"(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"(?!\d)(?!,\d)"
    r"(?:\s*(?P<scale>thousand|million|billion|trillion|mn|bn|tn|k|m)\b)?",
    re.I,
)


@dataclass
class Finding:
    path: Path
    line: int
    kind: str
    text: str
    detail: str

    def __str__(self) -> str:
        try:
            shown = self.path.resolve().relative_to(REPO_ROOT)
        except ValueError:
            shown = self.path
        return f"{shown}:{self.line}: [{self.kind}] {self.text!r} {self.detail}"


class SetupError(Exception):
    pass


# --------------------------------------------------------------------------- results

def load_results(path: Path) -> dict[str, dict]:
    if not path.exists():
        raise SetupError(f"results file not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise SetupError(f"{path} is not valid JSON: {e}") from e
    results = data.get("results") if isinstance(data, dict) else None
    if not isinstance(results, dict):
        raise SetupError(f'{path} must be an object with a "results" mapping')
    problems = []
    for rid, entry in results.items():
        if not isinstance(entry, dict):
            problems.append(f"{rid}: entry must be an object")
            continue
        missing = [f for f in REQUIRED_FIELDS if entry.get(f) in (None, "")]
        if missing:
            problems.append(f"{rid}: missing {', '.join(missing)}")
        v = entry.get("value")
        if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)):
            problems.append(f"{rid}: value must be a finite number, got {v!r}")
        prod = entry.get("produced_by")
        if isinstance(prod, str) and prod:
            script = prod.split("::")[0]
            if not (REPO_ROOT / script).exists() and not (path.parent / script).exists():
                problems.append(f"{rid}: produced_by {prod!r} does not exist")
    if problems:
        raise SetupError(f"{path} schema errors:\n  " + "\n  ".join(problems))
    return results


# --------------------------------------------------------------------------- evidence

def load_evidence(evidence_dir: Path) -> dict[str, list[str]]:
    """Map source URL -> problems (empty list = valid entry)."""
    entries: dict[str, list[str]] = {}
    if not evidence_dir.exists():
        return entries
    for f in sorted(evidence_dir.rglob("*.md")):
        current = None
        block: dict = {}

        def close():
            if current is None:
                return
            probs = []
            if not block["retrieved"]:
                probs.append(f"{f.name}: no 'Retrieved: YYYY-MM-DD' line")
            if not block["quotes"]:
                probs.append(f"{f.name}: no '> verbatim quote' line")
            # a URL recorded more than once is valid if any of its entries is
            if current not in entries or not probs:
                entries[current] = probs

        for line in f.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\s*(?:[-*]\s*)?\**Source:?\**:?\s*<?(https?://\S+?)>?\s*$", line)
            if m:
                close()
                current = m.group(1).rstrip(".,;")
                block = {"retrieved": False, "quotes": False}
                continue
            if current is None:
                continue
            if re.match(r"^\s*(?:[-*]\s*)?\**Retrieved:?\**:?\s*\d{4}-\d{2}-\d{2}", line):
                block["retrieved"] = True
            if re.match(r"^\s*>\s*\S", line):
                block["quotes"] = True
        close()
    return entries


def normalise_url(u: str) -> str:
    return u.rstrip(".,;:").rstrip("/")


# --------------------------------------------------------------------------- prose

def _blank(match: re.Match) -> str:
    """Replace a match with spaces, keeping newlines so line numbers survive."""
    return re.sub(r"[^\n]", " ", match.group(0))


def strip_non_prose(text: str) -> str:
    text = FRONT_MATTER_RE.sub(_blank, text)
    text = FENCE_RE.sub(_blank, text)
    text = HTML_COMMENT_RE.sub(_blank, text)
    text = INLINE_CODE_RE.sub(_blank, text)
    text = LINK_TARGET_RE.sub(_blank, text)
    text = URL_RE.sub(_blank, text)
    text = FOOTNOTE_RE.sub(_blank, text)
    text = HEADING_NUMBER_RE.sub(lambda m: m.group(1) + " " * (len(m.group(0)) - len(m.group(1))), text)
    text = LIST_MARKER_RE.sub(lambda m: m.group(1) + " " * (len(m.group(0)) - len(m.group(1))), text)
    return text


def line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def block_start(text: str, pos: int) -> int:
    """Start of the block holding pos: after the last blank line, or at the last
    list item / heading start at or before pos."""
    blank = max(text.rfind("\n\n", 0, pos), text.rfind("\n \n", 0, pos))
    start = blank + 1 if blank >= 0 else 0
    line_start = text.rfind("\n", 0, pos) + 1
    for m in BLOCK_START_RE.finditer(text, start, pos):
        if m.start() <= line_start:
            start = max(start, m.start())
    return start


def label_at(text: str, pos: int) -> str:
    """'heading' for a heading line, else the label in force at pos ('' if none)."""
    line_start = text.rfind("\n", 0, pos) + 1
    if HEADING_LINE_RE.match(text, line_start):
        return "heading"
    found = ""
    for m in LABEL_RE.finditer(text, block_start(text, pos), pos):
        found = m.group(1)
    return found


def number_matches(prose: float, decimals: int, value: float, rel_tol: float) -> bool:
    p, v = abs(prose), abs(value)
    if abs(p - v) <= 0.5 * 10 ** (-decimals) + 1e-9 * max(1.0, v):
        return True
    return abs(p - v) <= rel_tol * max(abs(v), 1e-12)


def year_backer(year: str, results: dict[str, dict]) -> str | None:
    """Id of a result whose period/vintage contains the date, or whose value equals the year."""
    for rid, e in results.items():
        for key in ("period", "vintage"):
            if year in str(e.get(key, "")):
                return rid
        if year.isdigit() and isinstance(e.get("value"), (int, float)) and e["value"] == int(year):
            return rid
    return None


def year_backed(year: str, results: dict[str, dict]) -> bool:
    return year_backer(year, results) is not None


def nearest(prose: float, results: dict[str, dict]) -> str:
    best = min(
        results.items(),
        key=lambda kv: abs(abs(kv[1]["value"]) - abs(prose)),
        default=None,
    )
    if best is None:
        return "(results file is empty)"
    return f"(nearest artifact: {best[0]} = {best[1]['value']})"


@dataclass
class Claim:
    """One number, date or citation found in a note, with the linter's verdict.

    verdict is OK, UNBACKED, UNLABELLED or MISLABELLED; backing is the result id or
    evidence URL; label is OBS / MODEL / INTERP, "heading", or "" when missing.
    """
    path: Path
    line: int
    kind: str
    text: str
    verdict: str
    backing: str
    detail: str
    label: str = ""

    def finding(self) -> Finding:
        kind = "label" if self.verdict in ("UNLABELLED", "MISLABELLED") else self.kind
        return Finding(self.path, self.line, kind, self.text, self.detail)


def check_note(path: Path, results: dict[str, dict], evidence: dict[str, list[str]],
               rel_tol: float) -> list[Claim]:
    """Every claim in a note, backed or not, in document order."""
    raw = path.read_text(encoding="utf-8")
    claims: list[Claim] = []
    # labels are read from text with code, comments and front matter blanked
    labelled = FENCE_RE.sub(_blank, HTML_COMMENT_RE.sub(_blank, FRONT_MATTER_RE.sub(_blank, raw)))

    # citations (from the raw text, before URLs are stripped)
    for m in URL_RE.finditer(labelled):
        url = normalise_url(m.group(0))
        probs = None
        for src, p in evidence.items():
            if normalise_url(src) == url:
                probs = p
                if not p:
                    break
        line = line_of(raw, m.start())
        lab = label_at(labelled, m.start())
        if probs is None:
            claims.append(Claim(path, line, "citation", url, "UNBACKED", "",
                                "has no 'Source:' entry in the evidence directory", lab))
        elif probs:
            claims.append(Claim(path, line, "citation", url, "UNBACKED", url,
                                "evidence entry incomplete: " + "; ".join(probs), lab))
        else:
            claims.append(Claim(path, line, "citation", url, "OK", url, "", lab))

    prose = strip_non_prose(raw)

    # ISO dates first, then blank them so their parts are not re-read as numbers
    def check_date(m: re.Match) -> str:
        d = m.group(1)
        rid = year_backer(d, results)
        claims.append(Claim(path, line_of(prose, m.start()), "date", d,
                            "OK" if rid else "UNBACKED", rid or "",
                            "" if rid else "not found in any result's period/vintage",
                            label_at(labelled, m.start())))
        return " " * len(m.group(0))

    prose = ISO_DATE_RE.sub(check_date, prose)

    for m in NUMBER_RE.finditer(prose):
        num_txt = m.group("num")
        num = float(num_txt.replace(",", ""))
        decimals = len(num_txt.split(".")[1]) if "." in num_txt else 0
        lineno = line_of(prose, m.start())
        shown = (m.group("sign") + num_txt + (" " + m.group("scale") if m.group("scale") else "")).strip()

        if decimals == 0 and "," not in num_txt and 1800 <= num <= 2100 and not m.group("scale"):
            rid = year_backer(num_txt, results)
            claims.append(Claim(path, lineno, "date", shown, "OK" if rid else "UNBACKED", rid or "",
                                "" if rid else
                                "year not found in any result's period/vintage or values",
                                label_at(labelled, m.start())))
            continue

        candidates = [(num, decimals)]
        if m.group("scale"):
            factor = SCALE_WORDS[m.group("scale").lower()]
            # precision of "1.2 million" is 0.05 million
            candidates.append((num * factor, decimals - int(round(math.log10(factor)))))

        lab = label_at(labelled, m.start())
        rids = [rid for c, d in candidates for rid, e in results.items()
                if number_matches(c, d, e["value"], rel_tol)]
        if lab == "OBS":  # prefer a backing result that is not model output
            rids.sort(key=lambda r: results[r].get("kind") == "model")
        rid = rids[0] if rids else None
        claims.append(Claim(path, lineno, "number", shown, "OK" if rid else "UNBACKED", rid or "",
                            "" if rid else "matches no value in results " + nearest(num, results),
                            lab))

    for c in claims:
        if c.verdict != "OK":
            continue
        if c.label == "":
            c.verdict, c.detail = "UNLABELLED", "no [OBS]/[MODEL]/[INTERP] label before it in its block"
        elif (c.label == "OBS" and c.kind == "number"
              and results.get(c.backing, {}).get("kind") == "model"):
            c.verdict, c.detail = "MISLABELLED", f"labelled [OBS] but {c.backing} is model output"
    claims.sort(key=lambda c: c.line)
    return claims


def lint_note(path: Path, results: dict[str, dict], evidence: dict[str, list[str]],
              rel_tol: float) -> list[Finding]:
    return [c.finding() for c in check_note(path, results, evidence, rel_tol)
            if c.verdict != "OK"]


def collect_notes(paths: list[Path], evidence_dir: Path) -> list[Path]:
    out = []
    ev = evidence_dir.resolve()
    for p in paths:
        files = [p] if p.is_file() else sorted(p.rglob("*.md"))
        for f in files:
            r = f.resolve()
            if r == ev or ev in r.parents:
                continue
            out.append(f)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("paths", nargs="+", type=Path)
    ap.add_argument("--results", type=Path, default=REPO_ROOT / "results" / "results.json")
    ap.add_argument("--evidence", type=Path, default=REPO_ROOT / "notes" / "evidence")
    ap.add_argument("--rel-tol", type=float, default=0.001,
                    help="relative tolerance on top of rounding consistency (default 0.001)")
    args = ap.parse_args(argv)

    for p in args.paths:
        if not p.exists():
            print(f"claim_linter: path not found: {p}", file=sys.stderr)
            return 2

    notes = collect_notes(args.paths, args.evidence)
    try:
        results = load_results(args.results)
    except SetupError as e:
        if not notes:
            results = {}
        else:
            print(f"claim_linter: {e}", file=sys.stderr)
            return 2
    evidence = load_evidence(args.evidence)

    findings: list[Finding] = []
    for n in notes:
        findings.extend(lint_note(n, results, evidence, args.rel_tol))

    for f in findings:
        print(f)
    print(f"claim_linter: {len(notes)} note(s), {len(results)} result(s), "
          f"{len(evidence)} evidence source(s), {len(findings)} unbacked claim(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
