#!/usr/bin/env python3
"""Recompute every logged figure from pinned data and fail on any mismatch.

    python scripts/recompute.py [--json out.json] [--no-rerun]

Zero trust: a value in results/results.json is accepted only if it can be computed
again, now, from the checksummed files in data/raw/. Two independent routes:

1. Independent recompute. For an "observed" result built from one series with a
   named transform (level, yoy_pct, diff), load the recorded vintage of the series
   (checksum checked against data/series.toml or data/raw/MANIFEST.sha256) and apply
   the transform with datalayer.transforms. This does not use the analysis script.
2. Rerun. Run each `produced_by` script, with no arguments and no network, in a
   scratch copy of the repo whose results/results.json starts empty, and compare
   the value it writes. A script that does not write the result it is credited
   with fails: the rules say the script must be what wrote the value.

Then every claim in claims/claims_log.csv logged against the current version of a
note in notes/ (linter verdict OK, kind number) is checked against the result it
cites: that result must still exist and still match the number in the prose.

Verdicts per result:
  OK            every route that applies agrees with the recorded value
  STALE         recorded vintage is no longer the pinned one, but the recorded value
                recomputes from that (still checksummed) vintage. Warning only.
  MISMATCH      a route produced a different value                       -> fail
  NOT_REPRODUCED the produced_by script did not write this result, or failed -> fail
  UNREPRODUCIBLE the recorded vintage is not in data/raw/ or fails its checksum,
                or no route could recompute the value                    -> fail

Exit code: 0 no failures, 1 any failure, 2 setup error.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import claim_linter as cl  # noqa: E402
from claims.claimslog import LOG, read_csv, sha256_file  # noqa: E402
from datalayer import transforms  # noqa: E402
from datalayer.load import NotPinned, load_vintage  # noqa: E402
from datalayer.registry import RegistryError, get  # noqa: E402

RESULTS = ROOT / "results" / "results.json"
REL_TOL = 1e-9          # recomputation is deterministic: allow float noise only
# A "model" result may carry its own "rtol" (datalayer.record(rtol=...)) when it comes from
# an iterative optimiser whose last digits depend on the CPU (MLE fits: CI runners differ
# from the session). The rerun route then accepts that relative tolerance, never more
# than MAX_RTOL. Observed results and the independent route stay at REL_TOL.
MAX_RTOL = 1e-3
RERUN_TIMEOUT = 2400   # Tatu, 2026-12-16: slow GitHub runners took over 900 s for r1_expanding
FAILING = ("MISMATCH", "NOT_REPRODUCED", "UNREPRODUCIBLE")
# Any request a rerun script makes goes to a closed port: analysis reads data/raw only.
NO_NET = {"HTTP_PROXY": "http://127.0.0.1:9", "HTTPS_PROXY": "http://127.0.0.1:9",
          "http_proxy": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9",
          "NO_PROXY": "", "no_proxy": ""}


def same(a: float, b: float, rel_tol: float = REL_TOL) -> bool:
    return math.isclose(a, b, rel_tol=rel_tol, abs_tol=1e-12)


def rerun_tol(e: dict) -> float:
    """Tolerance for the rerun route: the result's own rtol for model output, capped."""
    t = e.get("rtol")
    if e.get("kind") != "model" or not isinstance(t, (int, float)) or isinstance(t, bool):
        return REL_TOL
    return min(max(float(t), REL_TOL), MAX_RTOL)


def independent(rid: str, e: dict, root: Path, registry: Path | None) -> tuple[str, str]:
    """(status, detail): status OK, MISMATCH, UNREPRODUCIBLE or n/a."""
    sids, vints = str(e["series_id"]).split("+"), str(e["vintage"]).split("+")
    if len(sids) != len(vints):
        return "UNREPRODUCIBLE", f"{len(sids)} series ids but {len(vints)} vintages"
    frames = []
    for sid, v in zip(sids, vints):
        try:
            frames.append(load_vintage(sid, v, root=root, registry=registry))
        except (NotPinned, RegistryError) as err:
            return "UNREPRODUCIBLE", str(err)
    if len(sids) != 1 or e.get("kind") == "model" or e.get("transform") not in transforms.TRANSFORMS:
        return "n/a", "not a single-series observed transform; rerun is the check"
    df = frames[0]
    try:
        got = transforms.apply(e["transform"], df, str(e.get("period", "")), df.attrs["frequency"])
    except (KeyError, ValueError) as err:
        return "n/a", f"transform cannot be applied from the record alone: {err}"
    if same(got, e["value"]):
        return "OK", f"{e['transform']}({sids[0]}@{vints[0]}, {e.get('period')}) = {got!r}"
    return "MISMATCH", f"recorded {e['value']!r}, recomputed {got!r} from {sids[0]}@{vints[0]}"


def scratch_copy(root: Path) -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="recompute-"))
    dest = tmp / "repo"
    shutil.copytree(root, dest, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"))
    (dest / "results").mkdir(exist_ok=True)
    (dest / "results" / "results.json").write_text('{\n  "results": {}\n}\n', encoding="utf-8")
    return dest


def rerun(script: str, root: Path) -> tuple[dict, str]:
    """Run one produced_by script in a scratch copy; (results it wrote, error or '')."""
    dest = scratch_copy(root)
    try:
        env = {**os.environ, **NO_NET, "PYTHONPATH": str(dest)}
        try:
            p = subprocess.run([sys.executable, script], cwd=dest, env=env, capture_output=True,
                               text=True, timeout=RERUN_TIMEOUT)
        except subprocess.TimeoutExpired:
            return {}, f"timed out after {RERUN_TIMEOUT}s"
        if p.returncode != 0:
            tail = (p.stderr or p.stdout).strip().splitlines()[-3:]
            return {}, f"exit {p.returncode}: " + " | ".join(tail)
        data = json.loads((dest / "results" / "results.json").read_text(encoding="utf-8"))
        return data.get("results", {}), ""
    finally:
        shutil.rmtree(dest.parent, ignore_errors=True)


def check_results(results: dict, root: Path = ROOT, registry: Path | None = None,
                  do_rerun: bool = True) -> list[dict]:
    rows = []
    by_script: dict[str, list[str]] = defaultdict(list)
    for rid, e in results.items():
        by_script[str(e["produced_by"]).split("::")[0]].append(rid)
    reruns = {s: rerun(s, root) for s in by_script} if do_rerun else {}

    for rid, e in sorted(results.items()):
        ind, ind_detail = independent(rid, e, root, registry)
        row = {"result": rid, "value": e["value"], "series_id": e["series_id"],
               "vintage": e["vintage"], "independent": ind, "independent_detail": ind_detail,
               "rerun": "skipped", "rerun_detail": "", "stale": ""}
        pinned = []
        for sid in str(e["series_id"]).split("+"):
            try:
                pinned.append(get(sid, registry).vintage if registry else get(sid).vintage)
            except RegistryError:
                pinned.append("?")
        if "+".join(pinned) != str(e["vintage"]):
            row["stale"] = f"pinned now {'+'.join(pinned)}"

        script = str(e["produced_by"]).split("::")[0]
        if do_rerun:
            wrote, err = reruns[script]
            new = wrote.get(rid)
            if err:
                row["rerun"], row["rerun_detail"] = "NOT_REPRODUCED", f"{script}: {err}"
            elif new is None:
                row["rerun"], row["rerun_detail"] = "NOT_REPRODUCED", f"{script} did not write {rid}"
            elif str(new.get("vintage")) != str(e["vintage"]):
                row["rerun"] = "n/a"
                row["rerun_detail"] = (f"script now reads vintage {new.get('vintage')} and gets "
                                       f"{new.get('value')!r}; recorded vintage {e['vintage']}")
            elif same(float(new["value"]), float(e["value"]), rerun_tol(e)):
                tol = rerun_tol(e)
                row["rerun"], row["rerun_detail"] = "OK", (
                    f"{script} wrote {new['value']!r}"
                    + (f" (within rtol {tol:g})" if tol > REL_TOL else ""))
            else:
                row["rerun"] = "MISMATCH"
                row["rerun_detail"] = (f"recorded {e['value']!r}, {script} now writes "
                                       f"{new['value']!r} (rtol {rerun_tol(e):g})")

        routes = [row["independent"], row["rerun"]]
        if "UNREPRODUCIBLE" in routes:
            verdict = "UNREPRODUCIBLE"
        elif "MISMATCH" in routes:
            verdict = "MISMATCH"
        elif "NOT_REPRODUCED" in routes:
            verdict = "NOT_REPRODUCED"
        elif "OK" in routes:
            verdict = "STALE" if row["stale"] else "OK"
        else:
            verdict = "UNREPRODUCIBLE"
            row["rerun_detail"] = (row["rerun_detail"] + "; " if row["rerun_detail"] else "") + \
                "no route recomputed the recorded value"
        row["verdict"] = verdict
        rows.append(row)
    return rows


def check_claims(results: dict, notes_dir: Path, log: Path, root: Path = ROOT) -> list[dict]:
    """Logged number claims of the current version of each note vs the result they cite."""
    current = {}
    if notes_dir.exists():
        ev = (notes_dir / "evidence").resolve()
        for f in notes_dir.rglob("*.md"):
            if ev in f.resolve().parents:
                continue
            try:
                current[f.resolve().relative_to(root).as_posix()] = sha256_file(f)
            except ValueError:
                current[f.as_posix()] = sha256_file(f)
    out, seen = [], set()
    for r in read_csv(log):
        if r["kind"] != "number" or r["linter_verdict"] != "OK" or current.get(r["note"]) != r["note_sha256"]:
            continue
        key = (r["note"], r["line"], r["claim"], r["backing"])
        if key in seen:
            continue
        seen.add(key)
        row = {"note": r["note"], "line": r["line"], "claim": r["claim"], "backing": r["backing"]}
        e = results.get(r["backing"])
        m = cl.NUMBER_RE.search(r["claim"])
        if e is None:
            row["verdict"], row["detail"] = "MISMATCH", f"result {r['backing']} no longer exists"
        elif not m:
            row["verdict"], row["detail"] = "MISMATCH", "logged claim has no number"
        else:
            txt = m.group("num")
            num = float(txt.replace(",", ""))
            dec = len(txt.split(".")[1]) if "." in txt else 0
            cands = [(num, dec)]
            if m.group("scale"):
                f = cl.SCALE_WORDS[m.group("scale").lower()]
                cands.append((num * f, dec - int(round(math.log10(f)))))
            ok = any(cl.number_matches(c, d, e["value"], 0.001) for c, d in cands)
            row["verdict"] = "OK" if ok else "MISMATCH"
            row["detail"] = f"{r['backing']} = {e['value']!r}"
        out.append(row)
    return out


def render(rrows: list[dict], crows: list[dict]) -> str:
    lines = ["## Recompute check (scripts/recompute.py)", "",
             f"{len(rrows)} result(s), {sum(r['verdict'] in FAILING for r in rrows)} failing; "
             f"{len(crows)} logged claim(s), {sum(r['verdict'] != 'OK' for r in crows)} failing.", ""]
    if rrows:
        lines += ["| result | verdict | independent | rerun | stale | detail |", "|---|---|---|---|---|---|"]
        for r in rrows:
            detail = "; ".join(x for x in (r["independent_detail"], r["rerun_detail"]) if x)
            lines.append(f"| {r['result']} | {r['verdict']} | {r['independent']} | {r['rerun']} | "
                         f"{r['stale']} | {detail.replace('|', '/')} |")
    if crows:
        lines += ["", "| note:line | claim | backing | verdict | detail |", "|---|---|---|---|---|"]
        for r in crows:
            lines.append(f"| {r['note']}:{r['line']} | {r['claim']} | {r['backing']} | "
                         f"{r['verdict']} | {r['detail']} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--results", type=Path, default=RESULTS)
    ap.add_argument("--notes", type=Path, default=ROOT / "notes")
    ap.add_argument("--log", type=Path, default=LOG)
    ap.add_argument("--json", type=Path, help="also write the rows as JSON here")
    ap.add_argument("--no-rerun", action="store_true", help="skip rerunning produced_by scripts")
    args = ap.parse_args(argv)
    try:
        results = cl.load_results(args.results)
    except cl.SetupError as e:
        print(f"recompute: {e}", file=sys.stderr)
        return 2
    rrows = check_results(results, do_rerun=not args.no_rerun)
    crows = check_claims(results, args.notes, args.log)
    text = render(rrows, crows)
    print(text, end="")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text)
    if args.json:
        args.json.write_text(json.dumps({"results": rrows, "claims": crows}, indent=2) + "\n",
                             encoding="utf-8")
    bad = sum(r["verdict"] in FAILING for r in rrows) + sum(r["verdict"] != "OK" for r in crows)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
