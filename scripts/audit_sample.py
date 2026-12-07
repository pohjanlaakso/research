#!/usr/bin/env python3
"""Draw the monthly hand-audit sample from the claims log.

    python scripts/audit_sample.py --month 2026-12 [--n 20] [--seed S]

Samples claims logged in that month that passed BOTH automated checks (that is
what a hand audit is for: what the linter and verifier missed), one row per
distinct claim in its latest logged version. Writes claims/audits/<month>.csv with
blank hand_verdict / source_checked / auditor / audit_comment columns for the
auditor to fill in:

    hand_verdict   CORRECT | WRONG (value or meaning differs from source)
                   | UNSUPPORTED (source does not say it)
    source_checked what was opened to check it (file in data/raw/, URL)

The seed defaults to the month string, so the same month always draws the same
sample. Refuses to overwrite an existing audit file.
"""
from __future__ import annotations

import argparse
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from claims.claimslog import AUDIT_FIELDS, AUDITS, LOG, append_csv, failed, read_csv  # noqa: E402


def eligible(rows: list[dict], month: str) -> list[dict]:
    latest: dict[tuple, dict] = {}
    for r in rows:
        if not r["logged_at_utc"].startswith(month) or r["kind"] == "none" or failed(r):
            continue
        latest[(r["note"], r["kind"], r["claim"], r["backing"])] = r
    return list(latest.values())


def sample(rows: list[dict], month: str, n: int, seed: str | None) -> list[dict]:
    pool = eligible(rows, month)
    rng = random.Random(seed if seed is not None else month)
    return rng.sample(pool, min(n, len(pool)))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--month", required=True, help="YYYY-MM")
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--seed")
    ap.add_argument("--log", type=Path, default=LOG)
    ap.add_argument("--out-dir", type=Path, default=AUDITS)
    args = ap.parse_args(argv)
    if not re.fullmatch(r"\d{4}-\d{2}", args.month):
        print("--month must be YYYY-MM", file=sys.stderr)
        return 2
    out = args.out_dir / f"{args.month}.csv"
    if out.exists():
        print(f"{out} exists; an audit sample is drawn once per month", file=sys.stderr)
        return 1
    picked = sample(read_csv(args.log), args.month, args.n, args.seed)
    if not picked:
        print(f"audit_sample: no passing claims logged in {args.month}; nothing to audit")
        return 0
    append_csv(out, AUDIT_FIELDS, picked)
    print(f"audit_sample: wrote {len(picked)} claim(s) to {out} "
          f"(pool of {len(eligible(read_csv(args.log), args.month))} passing claims)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
