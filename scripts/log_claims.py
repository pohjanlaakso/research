#!/usr/bin/env python3
"""Append every claim in the notes, with linter and verifier verdicts, to claims/claims_log.csv.

    python scripts/log_claims.py notes/ --model claude-opus-5-5 \
        [--verifier-report claims/verifier/<run_id>.md] [--run-id ID]

Run it at the end of every research run, after the claim linter and the verifier
subagent (see CLAUDE.md). Save the verifier's table to claims/verifier/<run_id>.md
first and pass it with --verifier-report; without it every claim is logged with
verifier_verdict = not_run.

The verifier lists failures only, and ends with `Reviewed: <note>:<lines>` lines
(e.g. `Reviewed: notes/a.md:3,7-9; notes/b.md:2`). A claim on a line it says it
reviewed and did not list is logged as OK; any other unlisted claim is not_reviewed.

Logs the claims as they stand, passing and failing: the log is the record of
how often drafts contained unbacked claims, so do not fix first and log after.
A claim the verifier reports that the linter did not see (e.g. a qualitative
external claim) is logged with kind = verifier and linter_verdict = n/a.
Exit code: 0 always once written (the linter is the gate, not this script).
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import claim_linter as cl  # noqa: E402
from claims.claimslog import LOG, LOG_FIELDS, append_csv, sha256_file  # noqa: E402

ROW_RE = re.compile(r"^\|(.+)\|\s*$")


def parse_verifier(report: Path) -> list[dict]:
    """Rows of the verifier's table: | file:line | claim | backing | verdict | why |."""
    rows = []
    for line in report.read_text(encoding="utf-8").splitlines():
        m = ROW_RE.match(line.strip())
        if not m:
            continue
        cells = [c.strip().strip("`") for c in m.group(1).split("|")]
        if len(cells) < 5 or set(cells[0]) <= set("-: ") or cells[0].lower().startswith("file"):
            continue
        loc, claim, backing, verdict, why = cells[:5]
        verdict = verdict.strip("* ").upper()
        fm = re.match(r"(.+?):(\d+)$", loc)
        rows.append({"file": fm.group(1) if fm else loc, "line": int(fm.group(2)) if fm else 0,
                     "claim": claim, "backing": backing, "verdict": verdict, "why": why})
    return rows


REVIEWED_RE = re.compile(r"^\W*reviewed\W*:\s*(.+)$", re.IGNORECASE)


def parse_reviewed(report: Path) -> dict[str, set[int]]:
    """Lines the verifier says it reviewed: `Reviewed: notes/a.md:3,7-9; notes/b.md:2`."""
    out: dict[str, set[int]] = {}
    for line in report.read_text(encoding="utf-8").splitlines():
        m = REVIEWED_RE.match(line.strip())
        if not m:
            continue
        for part in m.group(1).split(";"):
            fm = re.match(r"\s*`?(.+?):([\d,\s\-]+)`?\s*$", part)
            if not fm:
                continue
            lines = out.setdefault(fm.group(1).strip(), set())
            for tok in fm.group(2).replace(" ", "").split(","):
                if not tok:
                    continue
                a, _, b = tok.partition("-")
                lines.update(range(int(a), int(b or a) + 1))
    return out


def reviewed_line(note: str, line: int, reviewed: dict[str, set[int]]) -> bool:
    return any((note.endswith(f) or f.endswith(note)) and line in ls for f, ls in reviewed.items())


def rel(p: Path) -> str:
    try:
        return p.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return p.as_posix()


def match(claim: cl.Claim, vrows: list[dict], used: set[int]) -> dict | None:
    note = rel(claim.path)
    for i, v in enumerate(vrows):
        if i in used or v["line"] != claim.line:
            continue
        if not (note.endswith(v["file"]) or v["file"].endswith(note)):
            continue
        if claim.text.lstrip("-−+") in v["claim"]:
            used.add(i)
            return v
    return None


def collect(paths: list[Path], run_id: str, model: str, verifier: Path | None,
            results: Path, evidence: Path, now: str) -> list[dict]:
    res = cl.load_results(results) if results.exists() else {}
    ev = cl.load_evidence(evidence)
    vrows = parse_verifier(verifier) if verifier else []
    reviewed = parse_reviewed(verifier) if verifier else {}
    used: set[int] = set()
    rows = []
    for note in cl.collect_notes(paths, evidence):
        base = {"run_id": run_id, "logged_at_utc": now, "model": model, "note": rel(note),
                "note_sha256": sha256_file(note)}
        claims = cl.check_note(note, res, ev, 0.001)
        if not claims:  # still record that this version of the note was checked
            rows.append({**base, "line": 0, "kind": "none", "linter_verdict": "n/a",
                         "verifier_verdict": "not_run" if not verifier else "not_reviewed"})
        for c in claims:
            v = match(c, vrows, used) if verifier else None
            rows.append({**base, "line": c.line, "kind": c.kind, "claim": c.text,
                         "label": c.label, "backing": c.backing, "linter_verdict": c.verdict,
                         "verifier_verdict": v["verdict"] if v else
                         ("not_run" if not verifier else
                          "OK" if reviewed_line(rel(note), c.line, reviewed) else "not_reviewed"),
                         "verifier_why": v["why"] if v else ""})
        for i, v in enumerate(vrows):
            if i not in used and (rel(note).endswith(v["file"]) or v["file"].endswith(rel(note))):
                used.add(i)
                rows.append({**base, "line": v["line"], "kind": "verifier", "claim": v["claim"],
                             "backing": v["backing"], "linter_verdict": "n/a",
                             "verifier_verdict": v["verdict"], "verifier_why": v["why"]})
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("paths", nargs="+", type=Path)
    ap.add_argument("--model", required=True, help="model that wrote the notes, e.g. claude-opus-5-5")
    ap.add_argument("--verifier-report", type=Path)
    ap.add_argument("--run-id")
    ap.add_argument("--results", type=Path, default=ROOT / "results" / "results.json")
    ap.add_argument("--evidence", type=Path, default=ROOT / "notes" / "evidence")
    ap.add_argument("--log", type=Path, default=LOG)
    args = ap.parse_args(argv)

    now_dt = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    now = now_dt.isoformat().replace("+00:00", "Z")
    run_id = args.run_id or now_dt.strftime("%Y%m%dT%H%M%SZ")
    if args.verifier_report and not args.verifier_report.exists():
        print(f"verifier report not found: {args.verifier_report}", file=sys.stderr)
        return 2
    rows = collect(args.paths, run_id, args.model, args.verifier_report, args.results,
                   args.evidence, now)
    append_csv(args.log, LOG_FIELDS, rows)
    from claims.claimslog import failed
    rows_c = [r for r in rows if r["kind"] != "none"]
    n_fail = sum(failed(r) for r in rows_c)
    notes = len({r["note"] for r in rows})
    print(f"log_claims: run {run_id}: {len(rows_c)} claim(s) from {notes} note(s), "
          f"{n_fail} failed, appended to {rel(args.log)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
