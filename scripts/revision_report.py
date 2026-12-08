#!/usr/bin/env python3
"""Compare freshly fetched payloads in data/incoming/ with the pinned data/raw/ vintages.

    python -m datalayer.fetch --all                 # writes new payloads to data/incoming/
    python scripts/revision_report.py [--out report.md] [--json out.json]

For every series whose newest incoming payload differs from its pinned raw file, both
are parsed and compared observation by observation (same period and dimensions):
revised values, new periods, dropped periods. Then every result in results/results.json
built from that series is recomputed on the new payload where its transform allows,
and every note that cites an affected result is listed (from claims/claims_log.csv
backing and from the note's front matter `results:` list).

Nothing is promoted: data/raw/ and data/series.toml are never touched. A human decides
whether to adopt a new vintage with the `promote-vintage` label.

Prints REVISED=<n> as its last line: the number of series with changed values.
Exit code: 0 (the report is the output; a revision is not an error), 2 setup error.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from claims.claimslog import LOG, read_csv  # noqa: E402
from datalayer import transforms  # noqa: E402
from datalayer.load import NotPinned, frame, load  # noqa: E402
from datalayer.registry import load_registry  # noqa: E402
from datalayer.store import sha256_file  # noqa: E402

FRONT_RE = re.compile(r"\A---\n(.*?)\n---", re.S)


def newest_incoming(series, root: Path = ROOT) -> Path | None:
    d = root / "data" / "incoming" / series.source / series.id
    if not d.exists():
        return None
    files = sorted(p for p in d.iterdir() if p.is_file() and not p.name.endswith(".meta.json"))
    return files[-1] if files else None


def keyed(df) -> dict[tuple, float]:
    dims = sorted(c for c in df.columns if c not in ("value",))
    out = {}
    for rec in df.to_dict("records"):
        v = rec.get("value")
        if v is None or (isinstance(v, float) and math.isnan(v)):
            continue
        out[tuple((c, str(rec.get(c))) for c in dims)] = float(v)
    return out


def diff(old, new) -> dict:
    a, b = keyed(old), keyed(new)
    changed = [(k, a[k], b[k]) for k in a.keys() & b.keys()
               if not math.isclose(a[k], b[k], rel_tol=1e-12, abs_tol=0)]
    changed.sort(key=lambda t: -abs(t[2] - t[1]) / max(abs(t[1]), 1e-12))
    return {"changed": changed, "added": sorted(b.keys() - a.keys()),
            "removed": sorted(a.keys() - b.keys())}


def label(k: tuple) -> str:
    d = dict(k)
    extra = ", ".join(f"{c}={v}" for c, v in k if c != "period")
    return d.get("period", "?") + (f" ({extra})" if extra else "")


def notes_citing(rids: set[str], root: Path = ROOT, log: Path = LOG) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for r in read_csv(log):
        if r.get("backing") in rids and (root / r["note"]).exists():
            out.setdefault(r["backing"], set()).add(r["note"])
    notes = root / "notes"
    if notes.exists():
        for f in notes.rglob("*.md"):
            m = FRONT_RE.match(f.read_text(encoding="utf-8"))
            if not m:
                continue
            rm = re.search(r"^results:\s*\[(.*?)\]", m.group(1), re.M)
            for rid in re.findall(r"[\w.-]+", rm.group(1)) if rm else []:
                if rid in rids:
                    out.setdefault(rid, set()).add(f.relative_to(root).as_posix())
    return out


def compare(root: Path = ROOT, results_path: Path | None = None) -> list[dict]:
    results_path = results_path or root / "results" / "results.json"
    results = json.loads(results_path.read_text(encoding="utf-8")).get("results", {}) \
        if results_path.exists() else {}
    report = []
    for s in load_registry().values():
        inc = newest_incoming(s, root)
        if inc is None or not s.pinned:
            continue
        digest = sha256_file(inc)
        if digest == s.sha256:
            continue
        meta = json.loads(Path(str(inc) + ".meta.json").read_text(encoding="utf-8"))
        try:
            old = load(s.id, root=root)
        except NotPinned:
            continue
        new = frame(s, inc, meta.get("vintage", ""), digest, root)
        d = diff(old, new)
        entry = {"series_id": s.id, "pinned_vintage": s.vintage, "incoming": inc.relative_to(root).as_posix(),
                 "incoming_vintage": meta.get("vintage", ""), "n_changed": len(d["changed"]),
                 "added": [label(k) for k in d["added"]], "removed": [label(k) for k in d["removed"]],
                 "largest": [{"obs": label(k), "old": o, "new": n,
                              "pct": (n / o - 1) * 100 if o else None} for k, o, n in d["changed"][:10]],
                 "results": []}
        for rid, e in sorted(results.items()):
            if s.id not in str(e.get("series_id", "")).split("+"):
                continue
            row = {"result": rid, "recorded": e["value"], "recorded_vintage": e["vintage"], "new": None,
                   "detail": ""}
            if "+" not in str(e["series_id"]) and e.get("kind") != "model" \
                    and e.get("transform") in transforms.TRANSFORMS:
                try:
                    row["new"] = transforms.apply(e["transform"], new, str(e.get("period")), s.frequency)
                except (KeyError, ValueError) as err:
                    row["detail"] = f"cannot recompute on new payload: {err}"
            else:
                row["detail"] = "rerun its produced_by script after promotion to see the new value"
            entry["results"].append(row)
        cited = notes_citing({r["result"] for r in entry["results"]}, root)
        for r in entry["results"]:
            r["notes"] = sorted(cited.get(r["result"], set()))
        report.append(entry)
    return report


def render(report: list[dict]) -> str:
    revised = [r for r in report if r["n_changed"] or r["added"] or r["removed"]]
    lines = ["# Source revisions vs pinned data", "",
             "Computed by scripts/revision_report.py. Incoming payloads were fetched by the "
             "revision-watch workflow into data/incoming/. Nothing has been promoted: adopting a "
             "vintage is the human `promote-vintage` step.", ""]
    same = [r["series_id"] for r in report if r not in revised]
    if same:
        lines += [f"New payload bytes but identical values: {', '.join(same)}.", ""]
    if not revised:
        lines += ["No observation changed in any series."]
    for r in revised:
        lines += [f"## {r['series_id']}", "",
                  f"Pinned vintage {r['pinned_vintage']}; incoming vintage {r['incoming_vintage']} "
                  f"(`{r['incoming']}`).", "",
                  f"- Revised observations: {r['n_changed']}",
                  f"- New observations: {len(r['added'])}" + (f" ({', '.join(r['added'][:12])}"
                                                                + (", ..." if len(r['added']) > 12 else "") + ")"
                                                                if r['added'] else ""),
                  f"- Dropped observations: {len(r['removed'])}" + (f" ({', '.join(r['removed'][:12])})"
                                                                    if r['removed'] else ""), ""]
        if r["largest"]:
            lines += ["| observation | pinned | incoming | change % |", "|---|---|---|---|"]
            for x in r["largest"]:
                pct = "n/a" if x["pct"] is None else f"{x['pct']:+.3f}"
                lines.append(f"| {x['obs']} | {x['old']!r} | {x['new']!r} | {pct} |")
            lines.append("")
        if r["results"]:
            lines += ["Results built on this series:", "",
                      "| result | recorded (vintage) | on incoming payload | notes citing it | detail |",
                      "|---|---|---|---|---|"]
            for x in r["results"]:
                new = "" if x["new"] is None else repr(x["new"])
                lines.append(f"| {x['result']} | {x['recorded']!r} ({x['recorded_vintage']}) | {new} | "
                             f"{', '.join(x['notes']) or '(none)'} | {x['detail']} |")
            lines.append("")
        else:
            lines += ["No result in results/results.json uses this series.", ""]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path)
    ap.add_argument("--json", type=Path)
    args = ap.parse_args(argv)
    report = compare()
    text = render(report)
    print(text, end="")
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    if args.json:
        args.json.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    n = sum(1 for r in report if r["n_changed"] or r["added"] or r["removed"])
    print(f"REVISED={n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
