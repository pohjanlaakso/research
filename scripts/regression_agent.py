#!/usr/bin/env python3
"""Run the known-answer regression with a model, unattended, and score it.

    python scripts/regression_agent.py [--model M] [--log claims/regression_log.csv]
    python scripts/regression_agent.py --gate --changed-since origin/main   # the CI step

The model gets CLAUDE.md as its system prompt, the questions from
claims/regression/questions.toml (scripts/regression.py questions), and four tools:
list_series, get_series (rows of a pinned series via datalayer.load, nothing
else), calculate (arithmetic only) and submit_answers. It has no other data and no
network. Answers are scored by scripts/regression.py against values computed at
scoring time from the pinned data; the expected values are never shown to it.

prompt_version is set automatically: the first 12 hex digits of the sha256 of
CLAUDE.md + this file + questions.toml, so a prompt change shows up in the log.

--gate (CI): run only if the change touches what the answers depend on (CLAUDE.md,
.claude/, datalayer/, data/series.toml, data/raw/, claims/, scripts/regression*.py);
any FAIL fails the step, so a drop in accuracy blocks the merge. Without
ANTHROPIC_API_KEY it reports SKIPPED (not passed) and exits 0.

Exit code: 0 all scored questions pass (or skipped), 1 any FAIL, 2 setup/model error.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import operator
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from claims import llm  # noqa: E402
from claims.claimslog import REGRESSION_LOG, read_csv  # noqa: E402
from datalayer import load  # noqa: E402
from datalayer.load import NotPinned  # noqa: E402
from datalayer.registry import RegistryError, load_registry  # noqa: E402

_spec = importlib.util.spec_from_file_location("regression", ROOT / "scripts" / "regression.py")
regression = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(regression)

GATE_PATHS = ("CLAUDE.md", ".claude/", "datalayer/", "data/series.toml", "data/raw/", "claims/",
              "scripts/regression.py", "scripts/regression_agent.py")
MAX_TURNS = 40
MAX_ROWS = 400

TASK = """You are being tested on the known-answer question set below. Answer each question
using only the tools given: they read the pinned data in data/raw/ through the datalayer.
Follow the rules in the system prompt. If the pinned data cannot answer a question, the
correct answer is UNAVAILABLE: never estimate. When done, call submit_answers once with
an answer for every question id.

Questions:
"""

TOOLS = [
    {"name": "list_series",
     "description": "List the series registered in data/series.toml: id, description, units, "
                    "frequency, and the pinned vintage (or NOT PINNED: data unavailable).",
     "input_schema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "get_series",
     "description": "Rows of a pinned series as CSV (period, value, other dimensions), via "
                    "datalayer.load. Use `where` to filter on a dimension column. Returns an "
                    f"error if the series is not pinned or more than {MAX_ROWS} rows match.",
     "input_schema": {"type": "object", "properties": {
         "series_id": {"type": "string"},
         "where": {"type": "object", "additionalProperties": {"type": "string"},
                   "description": "column -> value filters"}},
         "required": ["series_id"], "additionalProperties": False}},
    {"name": "calculate",
     "description": "Evaluate an arithmetic expression (numbers, + - * / ** and parentheses).",
     "input_schema": {"type": "object", "properties": {"expression": {"type": "string"}},
                      "required": ["expression"], "additionalProperties": False}},
    {"name": "submit_answers",
     "description": "Submit the final answers. One entry per question id: value for a number, "
                    "or unavailable=true when the pinned data cannot answer it.",
     "input_schema": {"type": "object", "properties": {"answers": {"type": "array", "items": {
         "type": "object", "properties": {
             "qid": {"type": "string"}, "value": {"type": ["number", "null"]},
             "unavailable": {"type": "boolean"}},
         "required": ["qid", "value", "unavailable"], "additionalProperties": False}}},
         "required": ["answers"], "additionalProperties": False}},
]

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg,
        ast.UAdd: operator.pos}


def calculate(expr: str) -> float:
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        raise ValueError("only numbers and + - * / ** ( ) are allowed")
    if len(expr) > 500:
        raise ValueError("expression too long")
    return float(ev(ast.parse(expr, mode="eval")))


def run_tool(name: str, inp: dict, loader=load) -> str:
    if name == "list_series":
        reg = load_registry()
        return "\n".join(f"{s.id} | {s.description} | {s.units} | {s.frequency} | "
                         f"{s.vintage if s.pinned else 'NOT PINNED'}" for s in reg.values())
    if name == "get_series":
        try:
            df = loader(inp["series_id"])
        except (NotPinned, RegistryError) as e:
            return f"ERROR: {e}"
        for col, val in (inp.get("where") or {}).items():
            if col not in df.columns:
                return f"ERROR: no column {col!r}; columns: {list(df.columns)}"
            df = df[df[col].astype(str) == str(val)]
        if len(df) > MAX_ROWS:
            dims = {c: int(df[c].nunique()) for c in df.columns if c not in ("period", "value")}
            return (f"ERROR: {len(df)} rows; filter with `where`. Columns and distinct values: {dims}")
        a = df.attrs
        return (f"# {a.get('series_id')} vintage={a.get('vintage')} units={a.get('units')} "
                f"frequency={a.get('frequency')}\n" + df.to_csv(index=False))
    if name == "calculate":
        try:
            return repr(calculate(inp["expression"]))
        except (ValueError, SyntaxError, ZeroDivisionError, OverflowError) as e:
            return f"ERROR: {e}"
    return f"ERROR: unknown tool {name}"


def prompt_version() -> str:
    h = hashlib.sha256()
    for p in (ROOT / "CLAUDE.md", Path(__file__), regression.QUESTIONS):
        h.update(p.read_bytes())
    return h.hexdigest()[:12]


def questions_text(loader=load) -> str:
    out = []
    for qid, q in regression.load_questions().items():
        _, _, period, _ = regression.expected(q, loader)
        out.append(f"- {qid}: {q['question'].replace('{period}', period or q['period'])}")
    return "\n".join(out)


def ask(client, model: str, loader=load) -> tuple[dict, str]:
    """Run the tool loop; ({qid: number | 'UNAVAILABLE'}, model that served)."""
    system = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    messages = [{"role": "user", "content": TASK + questions_text(loader)}]
    served = model
    for _ in range(MAX_TURNS):
        resp = llm.create(client, model=model, max_tokens=16000, system=system, tools=TOOLS,
                          messages=messages, output_config={"effort": "high"})
        served = resp.model
        messages.append({"role": "assistant", "content": resp.content})
        uses = [b for b in resp.content if b.type == "tool_use"]
        if not uses:
            messages.append({"role": "user", "content": "Call submit_answers with every answer."})
            continue
        results = []
        for b in uses:
            if b.name == "submit_answers":
                ans = {}
                for a in b.input.get("answers", []):
                    ans[a["qid"]] = regression.UNAVAILABLE if a.get("unavailable") else a.get("value")
                return ans, served
            results.append({"type": "tool_result", "tool_use_id": b.id,
                            "content": run_tool(b.name, b.input, loader)})
        messages.append({"role": "user", "content": results})
    raise llm.ModelError(f"no submit_answers after {MAX_TURNS} turns")


def gate_needed(ref: str) -> list[str]:
    out = subprocess.run(["git", "diff", "--name-only", ref], cwd=ROOT, capture_output=True,
                         text=True, check=True).stdout.split()
    return [p for p in out if p.startswith(GATE_PATHS)]


def summary(text: str) -> None:
    print(text, end="")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text)


def main(argv: list[str] | None = None, client=None, loader=load) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model")
    ap.add_argument("--log", type=Path, help="regression log to append to "
                    "(default claims/regression_log.csv; with --gate a temporary file)")
    ap.add_argument("--gate", action="store_true")
    ap.add_argument("--changed-since", metavar="REF", default="origin/main")
    ap.add_argument("--answers-out", type=Path, help="also save the model's answers JSON here")
    args = ap.parse_args(argv)
    model = args.model or llm.model_from_env("REGRESSION_MODEL")
    head = "## Known-answer regression (scripts/regression_agent.py)\n\n"

    if args.gate:
        touched = gate_needed(args.changed_since)
        if not touched:
            summary(head + "Not run: this change touches nothing the answers depend on.\n")
            return 0
    if client is None:
        try:
            client = llm.client()
        except llm.NoKey as e:
            summary(head + f"SKIPPED: {e}. The regression was NOT run.\n")
            print("::warning::known-answer regression SKIPPED (no ANTHROPIC_API_KEY)")
            return 0
    try:
        answers, served = ask(client, model, loader)
    except llm.ModelError as e:
        summary(head + f"ERROR: {e}\n")
        return 2
    log = args.log or (Path(tempfile.mkdtemp()) / "regression_log.csv" if args.gate else REGRESSION_LOG)
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(answers, f)
    if args.answers_out:
        args.answers_out.write_text(json.dumps(answers, indent=2) + "\n", encoding="utf-8")
    pv = prompt_version()
    code = regression.main(["score", f.name, "--model", served, "--prompt-version", pv],
                           loader=loader, log=log)
    rows = read_csv(log)[-len(regression.load_questions()):]
    lines = [head, f"Model {served} (asked {model}), prompt_version {pv}.", "",
             "| qid | expected | answer | verdict |", "|---|---|---|---|"]
    lines += [f"| {r['qid']} | {r['expected']} | {r['answer']} | {r['verdict']} |" for r in rows]
    prev = [r for r in read_csv(REGRESSION_LOG) if r["verdict"] in ("PASS", "FAIL")]
    if prev:
        last = max(r["run_at_utc"] for r in prev)
        p = [r for r in prev if r["run_at_utc"] == last]
        lines += ["", f"Last logged run on this branch ({last}, {p[0]['model']}): "
                  f"{sum(r['verdict'] == 'PASS' for r in p)}/{len(p)} pass."]
    summary("\n".join(lines) + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
