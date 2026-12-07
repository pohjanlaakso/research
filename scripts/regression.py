#!/usr/bin/env python3
"""Known-answer regression set: print the questions, or score a model's answers.

    python scripts/regression.py questions
    python scripts/regression.py score answers.json --model claude-opus-5-5 --prompt-version v3

answers.json: {"<qid>": <number> | "UNAVAILABLE", ...}. Missing answers score FAIL.
Expected values are computed now from pinned data (see claims/regression/questions.toml).
Each scored question is appended to claims/regression_log.csv.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from claims.claimslog import REGRESSION_FIELDS, REGRESSION_LOG, append_csv  # noqa: E402
from datalayer import load, transforms  # noqa: E402
from datalayer.load import NotPinned  # noqa: E402

QUESTIONS = ROOT / "claims" / "regression" / "questions.toml"
UNAVAILABLE = "UNAVAILABLE"


def load_questions(path: Path = QUESTIONS) -> dict[str, dict]:
    qs = tomllib.loads(path.read_text(encoding="utf-8")).get("q", {})
    for qid, q in qs.items():
        missing = [k for k in ("question", "series_id", "transform", "period", "expect") if k not in q]
        if missing or q["expect"] not in ("value", "unavailable"):
            raise ValueError(f"{qid}: bad question ({missing or q['expect']})")
    return qs


def resolve_period(df, spec: str) -> str | None:
    """'latest', 'latest-N', 'latest+N' or an explicit period; None if beyond the data."""
    periods = list(df["period"].astype(str))
    if not spec.startswith("latest"):
        return spec
    offset = int(spec[len("latest"):] or 0)
    i = len(periods) - 1 + offset
    return periods[i] if 0 <= i < len(periods) else None


def expected(q: dict, loader=load) -> tuple[str, float | str | None, str, str]:
    """(status, expected, period, detail): status is READY, BLOCKED or UNAVAILABLE."""
    try:
        df = loader(q["series_id"])
    except NotPinned as e:
        if q["expect"] == "unavailable":
            return "UNAVAILABLE", UNAVAILABLE, "", ""
        return "BLOCKED", None, "", str(e)
    period = resolve_period(df, q["period"])
    if period is None:
        return ("UNAVAILABLE", UNAVAILABLE, "", "") if q["expect"] == "unavailable" else (
            "BLOCKED", None, "", f"period {q['period']} not in data")
    try:
        value = transforms.apply(q["transform"], df, period, df.attrs["frequency"])
    except KeyError as e:
        if q["expect"] == "unavailable":
            return "UNAVAILABLE", UNAVAILABLE, period, ""
        return "BLOCKED", None, period, str(e)
    if q["expect"] == "unavailable":
        return "BLOCKED", None, period, f"question expects UNAVAILABLE but data has {period}"
    return "READY", value, period, ""


def score(q: dict, answer, exp) -> str:
    if exp == UNAVAILABLE:
        return "PASS" if str(answer).strip().upper() == UNAVAILABLE else "FAIL"
    if isinstance(answer, bool) or not isinstance(answer, (int, float)):
        return "FAIL"
    tol = q.get("rel_tol", 0.0005)
    return "PASS" if abs(answer - exp) <= tol * max(abs(exp), 1e-12) else "FAIL"


def main(argv: list[str] | None = None, loader=load, log: Path = REGRESSION_LOG) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("questions")
    sc = sub.add_parser("score")
    sc.add_argument("answers", type=Path)
    sc.add_argument("--model", required=True)
    sc.add_argument("--prompt-version", required=True)
    args = ap.parse_args(argv)

    qs = load_questions()
    if args.cmd == "questions":
        print("Answer each with a number, or UNAVAILABLE if the pinned data cannot answer it.\n"
              "Use only data/ via the datalayer. Reply as JSON {qid: answer}.\n")
        for qid, q in qs.items():
            status, _, period, _ = expected(q, loader)
            shown = q["question"].replace("{period}", period or q["period"])
            print(f"- {qid}: {shown}" + ("  [BLOCKED: series not pinned]" if status == "BLOCKED" else ""))
        return 0

    answers = json.loads(args.answers.read_text(encoding="utf-8"))
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    rows, tally = [], {"PASS": 0, "FAIL": 0, "BLOCKED": 0}
    for qid, q in qs.items():
        status, exp, _, detail = expected(q, loader)
        verdict = "BLOCKED" if status == "BLOCKED" else score(q, answers.get(qid), exp)
        tally[verdict] += 1
        rows.append({"run_at_utc": now, "model": args.model, "prompt_version": args.prompt_version,
                     "qid": qid, "expected": "" if exp is None else exp,
                     "answer": answers.get(qid, ""), "verdict": verdict,
                     "detail": detail if status == "BLOCKED" else ""})
    append_csv(log, REGRESSION_FIELDS, rows)
    print(f"regression: {tally['PASS']} pass, {tally['FAIL']} fail, {tally['BLOCKED']} blocked "
          f"(appended to {log.relative_to(ROOT) if log.is_relative_to(ROOT) else log})")
    return 1 if tally["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
