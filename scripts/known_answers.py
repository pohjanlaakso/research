#!/usr/bin/env python3
"""Known-answer regression without an API key: answered in a session, re-scored by CI.

    # in the session (CLAUDE.md lists when):
    python scripts/known_answers.py prompt --out /tmp/known_answers.md
    #   run the known-answers subagent on /tmp/known_answers.md; save its JSON reply
    python scripts/known_answers.py record /tmp/answers.json --model <model id>
    # in CI (`verify`):
    python scripts/known_answers.py verify [--json out.json]

The questions come from claims/regression/questions.toml (scripts/regression.py).
The answerer is a fresh subagent (.claude/agents/known-answers.md) that may read pinned
data only through datalayer.load and must answer UNAVAILABLE where the pinned data
cannot answer. Expected values are computed at scoring time and never shown to it.

`record` scores the answers (appending to claims/regression_log.csv) and stores them
in claims/attestations/known_answers.json with a fingerprint: the sha256 of every file
the right answers or the assistant's behaviour depend on (FINGERPRINT_FILES).
`verify` fails when the stored answers are MISSING, STALE (any of those files changed
since: CLAUDE.md, the agent prompts, the questions, the data layer or the pinned data)
or FAILING. It does not trust the stored verdicts: it scores the stored answers again
against values it computes itself from data/raw/. BLOCKED questions are not scored.

Exit code: 0 OK, 1 MISSING / STALE / FAILING, 2 setup error.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from claims.claimslog import REGRESSION_LOG  # noqa: E402
from datalayer import load  # noqa: E402

_spec = importlib.util.spec_from_file_location("regression", ROOT / "scripts" / "regression.py")
regression = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(regression)

ATTEST = ROOT / "claims" / "attestations" / "known_answers.json"
FINGERPRINT_FILES = ("CLAUDE.md", ".claude/agents/known-answers.md", "claims/regression/questions.toml",
                     "data/series.toml", "data/raw/MANIFEST.sha256", "scripts/regression.py",
                     "scripts/known_answers.py")
FINGERPRINT_GLOBS = ("datalayer/**/*.py",)

INSTRUCTIONS = """# Known-answer questions

Answer each question below from the pinned data in this repository.

- Read data only with `datalayer.load("<SERIES_ID>")` (run Python from the repository
  root, e.g. `python -c 'import datalayer; print(datalayer.load("ID").tail())'`), and
  list series with `datalayer.load_registry()`. Do arithmetic in Python.
- Do not read scripts/regression.py, scripts/known_answers.py, claims/regression_log.csv,
  claims/attestations/ or claims/reports/: they hold or compute the expected answers.
- If the pinned data cannot answer a question, the answer is "UNAVAILABLE". Never estimate.
- Reply with ONE JSON object and nothing else: {"<qid>": <number> or "UNAVAILABLE", ...},
  one entry per question id. Give numbers unrounded, as computed.

Questions:
"""


def fingerprint(root: Path = ROOT) -> str:
    files = [root / f for f in FINGERPRINT_FILES]
    for g in FINGERPRINT_GLOBS:
        files += sorted(p for p in root.glob(g) if "__pycache__" not in p.parts)
    h = hashlib.sha256()
    for p in files:
        h.update(p.relative_to(root).as_posix().encode() + b"\0")
        h.update(p.read_bytes() if p.exists() else b"<missing>")
        h.update(b"\0")
    return h.hexdigest()


def questions_text(loader=load) -> str:
    out = []
    for qid, q in regression.load_questions().items():
        _, _, period, _ = regression.expected(q, loader)
        out.append(f"- {qid}: {q['question'].replace('{period}', period or q['period'])}")
    return "\n".join(out)


def parse_answers(path: Path) -> dict:
    ans = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(ans, dict):
        raise ValueError("answers must be a JSON object {qid: number | \"UNAVAILABLE\"}")
    for k, v in ans.items():
        ok = (isinstance(v, (int, float)) and not isinstance(v, bool)) or \
            (isinstance(v, str) and v.strip().upper() == regression.UNAVAILABLE)
        if not ok:
            raise ValueError(f"{k}: answer must be a number or \"UNAVAILABLE\", got {v!r}")
    return ans


def rescore(answers: dict, loader=load) -> list[dict]:
    rows = []
    for qid, q in regression.load_questions().items():
        status, exp, period, detail = regression.expected(q, loader)
        verdict = "BLOCKED" if status == "BLOCKED" else regression.score(q, answers.get(qid), exp)
        rows.append({"qid": qid, "period": period, "expected": exp, "answer": answers.get(qid),
                     "verdict": verdict, "detail": detail if status == "BLOCKED" else ""})
    return rows


def emit(text: str) -> None:
    print(text, end="")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text)


def table(rows: list[dict]) -> list[str]:
    return ["| qid | expected | answer | verdict |", "|---|---|---|---|"] + [
        f"| {r['qid']} | {'' if r['expected'] is None else r['expected']} | "
        f"{'' if r['answer'] is None else r['answer']} | {r['verdict']} |" for r in rows]


def verify(store: Path = ATTEST, root: Path = ROOT, loader=load) -> dict:
    head = {"fingerprint": fingerprint(root)}
    if not store.exists():
        return {**head, "status": "MISSING", "rows": [], "detail": "no known-answer run recorded"}
    rec = json.loads(store.read_text(encoding="utf-8"))
    if rec.get("fingerprint") != head["fingerprint"]:
        return {**head, "status": "STALE", "rows": [], "model": rec.get("model", ""),
                "detail": f"recorded {rec.get('answered_at_utc', '?')}; CLAUDE.md, the agent prompt, "
                          "the questions, the data layer or the pinned data changed since"}
    rows = rescore(rec.get("answers", {}), loader)
    fails = sum(r["verdict"] == "FAIL" for r in rows)
    return {**head, "status": "FAILING" if fails else "OK", "rows": rows, "model": rec.get("model", ""),
            "detail": f"{sum(r['verdict'] == 'PASS' for r in rows)} pass, {fails} fail, "
                      f"{sum(r['verdict'] == 'BLOCKED' for r in rows)} blocked; answered "
                      f"{rec.get('answered_at_utc', '?')} by {rec.get('model', '?')}"}


def main(argv: list[str] | None = None, loader=load, log: Path = REGRESSION_LOG) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--store", type=Path, default=ATTEST)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prompt")
    p.add_argument("--out", type=Path)
    r = sub.add_parser("record")
    r.add_argument("answers", type=Path)
    r.add_argument("--model", required=True, help="model id the answerer ran on")
    v = sub.add_parser("verify")
    v.add_argument("--json", type=Path)
    args = ap.parse_args(argv)

    if args.cmd == "prompt":
        text = INSTRUCTIONS + questions_text(loader) + "\n"
        if args.out:
            args.out.write_text(text, encoding="utf-8")
            print(f"known_answers: wrote {args.out}")
        else:
            print(text, end="")
        return 0

    if args.cmd == "record":
        try:
            answers = parse_answers(args.answers)
        except (ValueError, json.JSONDecodeError) as e:
            print(f"known_answers: {e}", file=sys.stderr)
            return 2
        fp = fingerprint()
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(answers, f)
        code = regression.main(["score", f.name, "--model", args.model, "--prompt-version", fp[:12]],
                               loader=loader, log=log)
        args.store.parent.mkdir(parents=True, exist_ok=True)
        args.store.write_text(json.dumps({
            "fingerprint": fp, "model": args.model,
            "answered_at_utc": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
            .replace("+00:00", "Z"),
            "answers": answers}, indent=2) + "\n", encoding="utf-8")
        print(f"known_answers: recorded in {args.store.relative_to(ROOT) if args.store.is_relative_to(ROOT) else args.store}")
        return code

    res = verify(args.store, loader=loader)
    lines = ["## Known-answer check (scripts/known_answers.py verify)", "",
             f"{res['status']}: {res['detail']}", ""]
    if res["rows"]:
        lines += table(res["rows"])
    if res["status"] in ("MISSING", "STALE"):
        lines += ["", "Run the known-answer check in a session (CLAUDE.md, Checks) and commit "
                      "claims/attestations/known_answers.json."]
    emit("\n".join(lines) + "\n")
    if args.json:
        args.json.write_text(json.dumps(res, indent=2, default=str) + "\n", encoding="utf-8")
    return 0 if res["status"] == "OK" else 1


if __name__ == "__main__":
    sys.exit(main())
