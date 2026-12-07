#!/usr/bin/env python3
"""Hallucination-rate report from the claims log, audits and regression log.

    python scripts/claims_report.py [--month 2026-12] [--out claims/reports/2026-12.md]

Definitions (per month, by logged_at_utc / run_at_utc):
  checked         claims logged (kind != none), counting each run separately
  failed          linter_verdict not OK, or verifier MISMATCH / UNBACKED / MISLABELLED
  failure rate failed / checked: share of logged claims that failed a check
  fixed           failed claims that the latest later run of the same note no
                  longer fails (corrected or removed)
  still failing   failed and not fixed
  audit miss rate hand_verdict WRONG or UNSUPPORTED / audited, over claims that
                  passed both automated checks: what the checks miss
  regression      PASS / scored questions in the known-answer set (BLOCKED not scored)

This report is computed from the logs only; it is model-run bookkeeping, not research.
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from claims.claimslog import AUDITS, LOG, REGRESSION_LOG, failed, read_csv  # noqa: E402


def pct(a: int, b: int) -> str:
    return f"{100 * a / b:.1f}%" if b else "n/a"


def key(r: dict) -> tuple:
    return (r["note"], r["kind"], r["claim"])


def monthly(log: list[dict]) -> dict[str, dict]:
    rows = [r for r in log if r["kind"] != "none"]
    # latest run per note, and which claims fail in it
    runs_by_note: dict[str, list[str]] = defaultdict(list)
    for r in log:
        if r["run_id"] not in runs_by_note[r["note"]]:
            runs_by_note[r["note"]].append(r["run_id"])
    failing_in: dict[tuple, set] = defaultdict(set)  # (note, run) -> failing claim keys
    for r in rows:
        if failed(r):
            failing_in[(r["note"], r["run_id"])].add(key(r))

    out: dict[str, dict] = defaultdict(lambda: defaultdict(int))
    for r in rows:
        m = out[r["logged_at_utc"][:7]]
        m["checked"] += 1
        if not failed(r):
            continue
        m["failed"] += 1
        m[f"by_{r['kind']}"] += 1
        runs = runs_by_note[r["note"]]
        later = runs[runs.index(r["run_id"]) + 1:]
        if later and key(r) not in failing_in[(r["note"], later[-1])]:
            m["fixed"] += 1
        else:
            m["still_failing"] += 1
    return out


def audits(audit_dir: Path) -> dict[str, dict]:
    out = {}
    for f in sorted(audit_dir.glob("*.csv")):
        rows = read_csv(f)
        done = [r for r in rows if r.get("hand_verdict")]
        bad = [r for r in done if r["hand_verdict"] in ("WRONG", "UNSUPPORTED")]
        out[f.stem] = {"sampled": len(rows), "audited": len(done), "missed": len(bad)}
    return out


def regression(rows: list[dict]) -> dict[tuple, dict]:
    out: dict[tuple, dict] = defaultdict(lambda: defaultdict(int))
    for r in rows:
        k = (r["run_at_utc"][:7], r["model"], r["prompt_version"])
        out[k][r["verdict"]] += 1
    return out


def render(log, audit_dir, reg_rows, month=None) -> str:
    lines = ["# Claims report", "",
             "Computed by scripts/claims_report.py from claims/claims_log.csv, "
             "claims/audits/ and claims/regression_log.csv.", "",
             "## Automated checks", "",
             "| month | checked | failed | failure rate | fixed | still failing |"
             " number | date | citation | verifier-only |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for m, s in sorted(monthly(log).items()):
        if month and m != month:
            continue
        lines.append(f"| {m} | {s['checked']} | {s['failed']} | {pct(s['failed'], s['checked'])} | "
                     f"{s['fixed']} | {s['still_failing']} | {s['by_number']} | {s['by_date']} | "
                     f"{s['by_citation']} | {s['by_verifier']} |")
    lines += ["", "## Hand audits", "",
              "| month | sampled | audited | wrong or unsupported | audit miss rate |",
              "|---|---|---|---|---|"]
    for m, s in audits(audit_dir).items():
        if month and m != month:
            continue
        lines.append(f"| {m} | {s['sampled']} | {s['audited']} | {s['missed']} | "
                     f"{pct(s['missed'], s['audited'])} |")
    lines += ["", "## Known-answer regression", "",
              "| month | model | prompt version | pass | fail | blocked | pass rate |",
              "|---|---|---|---|---|---|---|"]
    for (m, model, pv), s in sorted(regression(reg_rows).items()):
        if month and m != month:
            continue
        scored = s["PASS"] + s["FAIL"]
        lines.append(f"| {m} | {model} | {pv} | {s['PASS']} | {s['FAIL']} | {s['BLOCKED']} | "
                     f"{pct(s['PASS'], scored)} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--month")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--log", type=Path, default=LOG)
    ap.add_argument("--audits", type=Path, default=AUDITS)
    ap.add_argument("--regression-log", type=Path, default=REGRESSION_LOG)
    args = ap.parse_args(argv)
    text = render(read_csv(args.log), args.audits, read_csv(args.regression_log), args.month)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"claims_report: wrote {args.out}")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
