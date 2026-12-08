#!/usr/bin/env python3
"""Check the hypothesis registry and the register-then-test order (CI, `verify`).

    python scripts/check_hypotheses.py [--base origin/main]

Rules (docs/forecasting.md, part 1):
  1. Every hypotheses/H-NNNN-*.md has TOML front matter between `+++` lines with all
     required fields, an id matching its file name, and only series pinned in
     data/series.toml.
  2. Frozen fields of a hypothesis already on the base branch do not change unless
     the same PR appends an [[amendments]] entry naming the changed fields.
     Amendments are append-only; a registered hypothesis is never deleted
     (set status = "withdrawn" instead).
  3. analysis/H-NNNN*.py may only be added or changed in a PR whose base already has
     hypothesis H-NNNN (so registration and test are separate PRs).
  4. Proof from git history: on the first-parent history of HEAD, the commit that
     added each analysis/H-NNNN*.py comes strictly after the commit that added the
     hypothesis. This holds on main too, where there is no base to compare with.
  5. Every result in results/results.json produced by analysis/H-NNNN*.py names only
     series listed in that hypothesis.
  6. status = "tested" needs analysis/H-NNNN*.py.

Exit code: 0 ok, 1 any violation.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HYP_DIR = "hypotheses"
ANALYSIS_DIR = "analysis"
FILE_RE = re.compile(r"^(H-\d{4})-[a-z0-9-]+\.md$")
ANALYSIS_RE = re.compile(r"^(H-\d{4})[a-z0-9_-]*\.py$")
FROZEN = ("statement", "prediction", "series", "sample", "transforms", "test",
          "decision_rule", "alpha", "family")
REQUIRED = ("id", "title", "registered", "status") + FROZEN
STATUSES = ("registered", "tested", "withdrawn")


class HypothesisError(ValueError):
    pass


def parse(text: str) -> dict:
    """Front matter of a hypothesis file as a dict."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "+++":
        raise HypothesisError("file must start with a `+++` line (TOML front matter)")
    try:
        end = next(i for i, ln in enumerate(lines[1:], 1) if ln.strip() == "+++")
    except StopIteration:
        raise HypothesisError("front matter has no closing `+++` line") from None
    try:
        return tomllib.loads("\n".join(lines[1:end]))
    except tomllib.TOMLDecodeError as e:
        raise HypothesisError(f"front matter is not valid TOML: {e}") from None


def validate(h: dict, filename: str, pinned: set[str]) -> list[str]:
    errs = []
    m = FILE_RE.match(filename)
    if not m:
        errs.append("file name must be H-NNNN-<slug>.md (lower-case slug)")
    elif h.get("id") != m.group(1):
        errs.append(f"id {h.get('id')!r} does not match file name {m.group(1)}")
    for k in REQUIRED:
        v = h.get(k)
        if v is None or v == "" or v == []:
            errs.append(f"field {k!r} is empty")
    if h.get("status") not in STATUSES:
        errs.append(f"status must be one of {STATUSES}")
    a = h.get("alpha")
    if not isinstance(a, (int, float)) or isinstance(a, bool) or not 0 < a < 1:
        errs.append("alpha must be a number in (0, 1)")
    series = h.get("series")
    if not isinstance(series, list):
        errs.append("series must be a list of series IDs")
    else:
        bad = [s for s in series if s not in pinned]
        if bad:
            errs.append(f"series not pinned in data/series.toml: {bad} (an unpinned series "
                        "blocks registration; fetch and promote it first)")
    am = h.get("amendments", [])
    if not isinstance(am, list) or any(not isinstance(x, dict) for x in am):
        errs.append("amendments must be [[amendments]] tables")
    else:
        for i, x in enumerate(am):
            for k in ("date", "fields", "reason"):
                if not x.get(k):
                    errs.append(f"amendment {i + 1} has no {k!r}")
    return errs


def frozen(h: dict) -> dict:
    return {k: h.get(k) for k in FROZEN}


def compare(old: dict, new: dict) -> list[str]:
    """Rule 2 for one hypothesis: base version `old`, PR version `new`."""
    errs = []
    old_am, new_am = old.get("amendments", []), new.get("amendments", [])
    if new_am[:len(old_am)] != old_am:
        errs.append("amendments are append-only: an existing entry was edited or removed")
    changed = [k for k in FROZEN if old.get(k) != new.get(k)]
    if changed:
        added = new_am[len(old_am):]
        covered = {f for x in added for f in (x.get("fields") or [])}
        missing = [k for k in changed if k not in covered]
        if missing:
            errs.append(f"frozen fields changed without a new [[amendments]] entry naming "
                        f"them: {missing}")
    if old.get("id") != new.get("id"):
        errs.append("id changed")
    return errs


# ---------------------------------------------------------------- git helpers
def git(*args: str, root: Path = ROOT) -> str:
    r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout


def files_at(ref: str, folder: str, root: Path = ROOT) -> list[str]:
    out = git("ls-tree", "-r", "--name-only", ref, "--", folder + "/", root=root)
    return [ln for ln in out.splitlines() if ln]


def show(ref: str, path: str, root: Path = ROOT) -> str:
    return git("show", f"{ref}:{path}", root=root)


def changed_since(base: str, root: Path = ROOT) -> list[str]:
    out = git("diff", "--name-only", "--diff-filter=ACMR", f"{base}...HEAD", root=root)
    return [ln for ln in out.splitlines() if ln]


def first_parent_order(root: Path = ROOT) -> dict[str, int]:
    """Commit sha -> position on the first-parent history of HEAD (0 = oldest)."""
    shas = git("rev-list", "--first-parent", "--reverse", "HEAD", root=root).split()
    return {s: i for i, s in enumerate(shas)}


def added_in(path: str, order: dict[str, int], root: Path = ROOT) -> int | None:
    """Position of the first-parent commit that first added `path`, or None."""
    out = git("log", "--first-parent", "--diff-merges=first-parent", "--diff-filter=A",
              "--format=%H", "HEAD", "--", path, root=root)
    pos = [order[s] for s in out.split() if s in order]
    return min(pos) if pos else None


# ---------------------------------------------------------------- main check
def pinned_series(root: Path) -> set[str]:
    reg = tomllib.loads((root / "data" / "series.toml").read_text(encoding="utf-8"))
    return {k for k, v in reg.get("series", {}).items() if v.get("vintage") and v.get("sha256")}


def load_all(root: Path) -> tuple[dict[str, dict], dict[str, str], list[str]]:
    """{id: front matter}, {id: relative path}, errors."""
    hyps, paths, errs = {}, {}, []
    pinned = pinned_series(root)
    for p in sorted((root / HYP_DIR).glob("H-*.md")):
        rel = p.relative_to(root).as_posix()
        try:
            h = parse(p.read_text(encoding="utf-8"))
        except HypothesisError as e:
            errs.append(f"{rel}: {e}")
            continue
        errs += [f"{rel}: {e}" for e in validate(h, p.name, pinned)]
        hid = h.get("id")
        if hid in hyps:
            errs.append(f"{rel}: duplicate id {hid} (also {paths[hid]})")
        hyps[hid], paths[hid] = h, rel
    return hyps, paths, errs


def analysis_files(root: Path) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for p in sorted((root / ANALYSIS_DIR).glob("H-*.py")):
        m = ANALYSIS_RE.match(p.name)
        if m:
            out.setdefault(m.group(1), []).append(p.relative_to(root).as_posix())
    return out


def check(root: Path = ROOT, base: str | None = None, history: bool = True) -> list[str]:
    hyps, paths, errs = load_all(root)
    analyses = analysis_files(root)
    for p in sorted((root / ANALYSIS_DIR).glob("*.py")):
        if p.name.startswith("H-") and not ANALYSIS_RE.match(p.name):
            errs.append(f"{p.relative_to(root).as_posix()}: name must be H-NNNN[_suffix].py")

    for hid, files in analyses.items():
        if hid not in hyps:
            errs.append(f"{files[0]}: no hypothesis {hid} in {HYP_DIR}/")
        elif hyps[hid].get("status") == "withdrawn":
            errs.append(f"{files[0]}: hypothesis {hid} is withdrawn")
    for hid, h in hyps.items():
        if h.get("status") == "tested" and hid not in analyses:
            errs.append(f"{paths[hid]}: status is 'tested' but there is no analysis/{hid}*.py")

    # Rule 5: results name only registered series.
    res_path = root / "results" / "results.json"
    if res_path.exists():
        results = json.loads(res_path.read_text(encoding="utf-8")).get("results", {})
        for rid, r in results.items():
            m = ANALYSIS_RE.match(Path(str(r.get("produced_by", "")).split("::")[0]).name)
            if not m or not str(r.get("produced_by", "")).startswith(ANALYSIS_DIR + "/"):
                continue
            h = hyps.get(m.group(1))
            allowed = set(h.get("series") or []) if h else set()
            used = set(str(r.get("series_id", "")).split("+"))
            if used - allowed:
                errs.append(f"results.json {rid}: series {sorted(used - allowed)} are not "
                            f"registered in {m.group(1)}")

    if base:
        base_hyp = {}
        for rel in files_at(base, HYP_DIR, root):
            name = Path(rel).name
            if not FILE_RE.match(name):
                continue
            try:
                h = parse(show(base, rel, root))
            except HypothesisError:
                continue
            base_hyp[h.get("id")] = (rel, h)
        for hid, (rel, old) in base_hyp.items():
            if hid not in hyps:
                errs.append(f"{rel}: registered hypothesis {hid} was deleted or renamed; set "
                            "status = \"withdrawn\" instead")
                continue
            errs += [f"{paths[hid]}: {e}" for e in compare(old, hyps[hid])]
        for rel in changed_since(base, root):
            m = ANALYSIS_RE.match(Path(rel).name)
            if rel.startswith(ANALYSIS_DIR + "/") and m and m.group(1) not in base_hyp:
                errs.append(f"{rel}: hypothesis {m.group(1)} is not on {base} yet. Register "
                            "it in its own PR first; the test comes in a later PR")

    if history:
        order = first_parent_order(root)
        for hid, files in analyses.items():
            if hid not in hyps:
                continue
            h_pos = added_in(paths[hid], order, root)
            for rel in files:
                a_pos = added_in(rel, order, root)
                if a_pos is None or h_pos is None:
                    continue  # not committed yet (local run) or path renamed: rule 3 covers PRs
                if a_pos <= h_pos:
                    errs.append(f"{rel}: added in the same or an earlier main commit than "
                                f"{paths[hid]}; the hypothesis must be merged first")
    return errs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", help="base ref of the PR, e.g. origin/main")
    ap.add_argument("--no-history", action="store_true", help="skip the git-history check")
    args = ap.parse_args(argv)
    errs = check(ROOT, args.base, history=not args.no_history)
    n = len(list((ROOT / HYP_DIR).glob("H-*.md")))
    for e in errs:
        print(f"FAIL {e}")
    print(f"check_hypotheses: {n} hypotheses, {len(errs)} problems")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
