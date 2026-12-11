#!/usr/bin/env python3
"""Independent code review of a branch's code changes, recorded for CI.

No API key: the reviewer is a fresh Claude Code subagent (`code-reviewer`, see
.claude/agents/code-reviewer.md) run by the session that wrote the code. This script
prepares what the reviewer sees, checks its reply mechanically, stores it, and lets CI
check that a current review exists.

    # in the session, before opening a PR that changes code (CLAUDE.md, Checks):
    python scripts/code_review.py prepare --out /tmp/review.md
    #   run the code-reviewer subagent on /tmp/review.md; save its JSON reply to /tmp/review.json
    python scripts/code_review.py record /tmp/review.json --model <model id> \
        [--dismiss F3 "why the finding is wrong"]
    # in CI (`verify`):
    python scripts/code_review.py verify [--base origin/main]

Scope: files changed since the merge-base with --base whose path matches CODE (Python,
shell, workflows, agent definitions, feature/target specs). The fingerprint (sha256)
covers each file's path and current content plus the reviewer instructions, so any
later edit to a reviewed file, or to the instructions, makes the review STALE.

The reviewer returns JSON:
  files_reviewed  every in-scope path it read (must cover the whole scope)
  findings        [{id, severity: blocker|major|minor, category, file, line, issue,
                    evidence}] where `evidence` is code copied verbatim from `file`
  summary         one paragraph
A finding counts only if its file is in scope and its evidence text is found in that
file, so a reviewer cannot report code that is not there. `verify` fails while any
blocker is neither fixed (a new review no longer reports it) nor dismissed with a
reason. Dismissals are printed in the report and the CI summary for the human reviewer.

Records: claims/review/<fingerprint[:16]>.json and .md (one pair per review, so
parallel branches never conflict). Exit code: 0 OK, 1 failure, 2 setup error.
"""
from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENT = ROOT / ".claude" / "agents" / "code-reviewer.md"
STORE = ROOT / "claims" / "review"
CODE = ["*.py", "*.sh", ".github/workflows/*.yml", ".github/workflows/*.yaml",
        ".claude/agents/*.md", "features/*.toml", "forecasting/*.toml", "pytest.ini",
        "requirements*.txt"]
EXCLUDE = ["data/*", "claims/*"]
SEVERITIES = ("blocker", "major", "minor")
CATEGORIES = ("correctness", "math", "leakage", "rules", "tests", "other")


class SetupError(Exception):
    pass


def git(*args: str, root: Path = ROOT) -> str:
    r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    if r.returncode != 0:
        raise SetupError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout


def in_scope(path: str) -> bool:
    if any(fnmatch.fnmatch(path, p) for p in EXCLUDE):
        return False
    return any(fnmatch.fnmatch(path, p) for p in CODE)


def changed(base: str, root: Path = ROOT) -> tuple[str, list[str]]:
    """Merge-base with `base`, and in-scope paths changed since it (working tree
    included, untracked files included)."""
    mb = git("merge-base", "HEAD", base, root=root).strip()
    paths = set(git("diff", "--name-only", mb, root=root).split())
    paths |= set(git("ls-files", "--others", "--exclude-standard", root=root).split())
    return mb, sorted(p for p in paths if in_scope(p))


def fingerprint(paths: list[str], root: Path = ROOT, agent: Path = AGENT) -> str:
    h = hashlib.sha256()
    for p in paths:
        f = root / p
        h.update(p.encode() + b"\0")
        h.update(hashlib.sha256(f.read_bytes()).digest() if f.exists() else b"DELETED")
    h.update(agent.read_bytes() if agent.exists() else b"NO-AGENT")
    return h.hexdigest()


def prompt(base: str, mb: str, paths: list[str], fp: str, root: Path = ROOT) -> str:
    diff = git("diff", "--no-color", "-U5", mb, "--", *paths, root=root) if paths else ""
    new = [p for p in paths if not git("ls-files", p, root=root).strip()]
    lines = [
        "# Code review request",
        "",
        f"Fingerprint: {fp}",
        f"Base: {base} (merge-base {mb[:12]})",
        "",
        "Review the changes below under the instructions in .claude/agents/code-reviewer.md",
        "(read CLAUDE.md, docs/forecast-methods.md and docs/testing.md as needed). Read each",
        "changed file in full, not only the diff. Reply with the JSON object only.",
        "",
        "## Files in scope",
        "",
        *[f"- {p}{'  (new, untracked)' if p in new else ''}" for p in paths],
        "",
        "## Diff",
        "",
        "```diff",
        diff.rstrip(),
        "```",
    ]
    return "\n".join(lines) + "\n"


def check_reply(reply: dict, paths: list[str], root: Path = ROOT) -> list[dict]:
    """Validate the reviewer's reply; return its findings, each with `valid` and `why`."""
    if not isinstance(reply, dict):
        raise SetupError("reply must be a JSON object")
    for k in ("files_reviewed", "findings", "summary"):
        if k not in reply:
            raise SetupError(f"reply lacks {k!r}")
    missing = sorted(set(paths) - set(reply["files_reviewed"]))
    if missing:
        raise SetupError(f"files_reviewed does not cover: {', '.join(missing)}")
    out, ids = [], set()
    for f in reply["findings"]:
        for k in ("id", "severity", "category", "file", "line", "issue", "evidence"):
            if k not in f:
                raise SetupError(f"finding {f.get('id', '?')} lacks {k!r}")
        if f["id"] in ids:
            raise SetupError(f"duplicate finding id {f['id']}")
        ids.add(f["id"])
        if f["severity"] not in SEVERITIES or f["category"] not in CATEGORIES:
            raise SetupError(f"finding {f['id']}: bad severity or category")
        g = dict(f)
        path = root / f["file"]
        if f["file"] not in paths:
            g["valid"], g["why"] = False, "file not in review scope"
        elif not path.exists():
            g["valid"], g["why"] = False, "file does not exist"
        elif not str(f["evidence"]).strip() or str(f["evidence"]).strip() not in path.read_text(encoding="utf-8"):
            g["valid"], g["why"] = False, "evidence text not found in file"
        else:
            g["valid"], g["why"] = True, ""
        out.append(g)
    return out


def status(record: dict) -> tuple[str, list[dict]]:
    open_blockers = [f for f in record["findings"]
                     if f["valid"] and f["severity"] == "blocker"
                     and f["id"] not in record.get("dismissed", {})]
    return ("FAILING" if open_blockers else "OK"), open_blockers


def report(rec: dict) -> str:
    st, _ = status(rec)
    lines = [f"## Code review {rec['fingerprint'][:16]} ({rec['model']}, {rec['reviewed_at_utc']})",
             "", f"Status: **{st}**. Scope: {len(rec['files'])} file(s).", "",
             rec["summary"].strip(), ""]
    if rec["findings"]:
        lines += ["| id | severity | category | file:line | issue | counted | dismissed |",
                  "|---|---|---|---|---|---|---|"]
        for f in rec["findings"]:
            d = rec.get("dismissed", {}).get(f["id"], "")
            lines.append(f"| {f['id']} | {f['severity']} | {f['category']} | {f['file']}:{f['line']} | "
                         f"{str(f['issue']).replace('|', '/')} | "
                         f"{'yes' if f['valid'] else 'no: ' + f['why']} | {d.replace('|', '/')} |")
    else:
        lines.append("No findings.")
    return "\n".join(lines) + "\n"


def emit(text: str) -> None:
    print(text, end="")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text)


def cmd_prepare(args) -> int:
    mb, paths = changed(args.base)
    fp = fingerprint(paths)
    if not paths:
        print("code_review: no code changes in scope; no review needed")
        return 0
    text = prompt(args.base, mb, paths, fp)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
        print(f"code_review: wrote {args.out} ({len(paths)} file(s), fingerprint {fp[:16]})")
    else:
        print(text, end="")
    return 0


def cmd_record(args) -> int:
    _, paths = changed(args.base)
    if not paths:
        raise SetupError("no code changes in scope; nothing to record")
    reply = json.loads(args.reply.read_text(encoding="utf-8"))
    findings = check_reply(reply, paths)
    known = {f["id"] for f in findings}
    dismissed = {}
    for fid, why in args.dismiss or []:
        if fid not in known or not why.strip():
            raise SetupError(f"--dismiss {fid}: unknown id or empty reason")
        dismissed[fid] = why.strip()
    fp = fingerprint(paths)
    rec = {"fingerprint": fp, "base": args.base, "files": paths, "model": args.model,
           "reviewed_at_utc": dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
           .isoformat().replace("+00:00", "Z"),
           "summary": reply["summary"], "findings": findings, "dismissed": dismissed,
           "reply": reply}
    args.store.mkdir(parents=True, exist_ok=True)
    (args.store / f"{fp[:16]}.json").write_text(
        json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    text = report(rec)
    (args.store / f"{fp[:16]}.md").write_text(text, encoding="utf-8")
    print(text, end="")
    st, _ = status(rec)
    print(f"code_review: {st}; recorded claims/review/{fp[:16]}.json")
    return 0 if st == "OK" else 1


def verify(base: str, store: Path, root: Path = ROOT, agent: Path = AGENT) -> dict:
    _, paths = changed(base, root=root)
    if not paths:
        return {"status": "OK", "detail": "no code changes in scope", "files": []}
    fp = fingerprint(paths, root=root, agent=agent)
    f = store / f"{fp[:16]}.json"
    if not f.exists():
        return {"status": "MISSING", "files": paths, "fingerprint": fp,
                "detail": "no review recorded for the current code (missing, or the code or "
                          "the reviewer instructions changed since the last review)"}
    rec = json.loads(f.read_text(encoding="utf-8"))
    if rec.get("fingerprint") != fp or sorted(rec.get("files", [])) != paths:
        return {"status": "STALE", "files": paths, "fingerprint": fp,
                "detail": "stored review does not match the current code"}
    try:
        findings = check_reply(rec["reply"], paths, root=root)
    except SetupError as e:
        return {"status": "FAILING", "files": paths, "detail": f"stored reply is invalid: {e}"}
    rec["findings"] = findings  # re-derived against the current files, not trusted
    st, blockers = status(rec)
    return {"status": st, "files": paths, "fingerprint": fp, "record": rec,
            "detail": f"{len(findings)} finding(s), {len(blockers)} open blocker(s), "
                      f"{len(rec.get('dismissed', {}))} dismissed; reviewed by {rec.get('model')}"}


def cmd_verify(args) -> int:
    r = verify(args.base, args.store)
    lines = ["## Code review (scripts/code_review.py verify)", "",
             f"Status: **{r['status']}**: {r['detail']}", ""]
    if r.get("record"):
        lines.append(report(r["record"]))
    elif r["status"] != "OK":
        lines.append("Run the code review in a session (CLAUDE.md, Checks).")
    emit("\n".join(lines) + "\n")
    return 0 if r["status"] == "OK" else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", default="origin/main")
    ap.add_argument("--store", type=Path, default=STORE)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare", help="write what the reviewer sees")
    p.add_argument("--out", type=Path)
    r = sub.add_parser("record", help="check the reviewer's reply and store it")
    r.add_argument("reply", type=Path)
    r.add_argument("--model", required=True)
    r.add_argument("--dismiss", nargs=2, action="append", metavar=("ID", "REASON"))
    sub.add_parser("verify", help="CI: a current review exists with no open blockers")
    args = ap.parse_args(argv)
    try:
        return {"prepare": cmd_prepare, "record": cmd_record, "verify": cmd_verify}[args.cmd](args)
    except SetupError as e:
        print(f"code_review: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
