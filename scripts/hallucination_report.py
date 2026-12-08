#!/usr/bin/env python3
"""Weekly hallucination-rate report and chart.

    # after the weekly checks have written their JSON (see .github/workflows/weekly-report.yml):
    python scripts/hallucination_report.py record --recompute rc.json --quotes q.json \
        --support s.json --known-answers k.json
    python scripts/hallucination_report.py render --out-dir claims/reports/weekly [--date 2026-12-14]

`record` appends one row per check to claims/zero_trust_log.csv (counts only):
    run_at_utc, check, checked, failed, unverified, detail
  recompute   results + logged claims recomputed; failed = MISMATCH / NOT_REPRODUCED /
              UNREPRODUCIBLE / logged claim no longer matching
  quotes      saved quotes fetched; failed = NOT_FOUND; unverified = UNREACHABLE
  support     support_check.py verify: judge rows of notes with a current check; failed =
              rows not OK; unverified = notes whose check is MISSING or STALE
  known_answers  known_answers.py verify: scored questions; failed = FAIL; unverified =
              questions, when the recorded answers are MISSING or STALE. Shown in the
              latest-run table only: the known-answer rate comes from regression_log.csv

`render` writes <date>.md and <date>.png. All rates are "share failing" (lower is better):
  claims failing     claims_log.csv: failed / checked, by ISO week (scripts/claims_report.py
                     definitions: linter not OK, or verifier MISMATCH / UNBACKED / MISLABELLED)
  checks failing     zero_trust_log.csv: (recompute + quotes + support failed) / checked, by week
  regression failing regression_log.csv: FAIL / (PASS + FAIL), by week; BLOCKED not scored
  audit misses       claims/audits/*.csv: WRONG or UNSUPPORTED / audited, by month. This is
                     the only rate that does not trust the system: it is Tatu's hand audit.
Unverified (UNREACHABLE quotes, notes or answers whose session check is missing or stale)
is reported separately, never as passed.
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from claims.claimslog import AUDITS, LOG, REGRESSION_LOG, append_csv, failed, read_csv  # noqa: E402

_spec = importlib.util.spec_from_file_location("claims_report", ROOT / "scripts" / "claims_report.py")
claims_report = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(claims_report)

ZT_LOG = ROOT / "claims" / "zero_trust_log.csv"
ZT_FIELDS = ("run_at_utc", "check", "checked", "failed", "unverified", "detail")
RECOMPUTE_FAIL = ("MISMATCH", "NOT_REPRODUCED", "UNREPRODUCIBLE")
# Reference categorical palette, slots 1-4 in fixed order (dataviz skill, light mode).
SERIES = [("claims", "Claims failing automated checks", "#257de0"),
          ("checks", "Recompute / quote / support checks failing", "#f47230"),
          ("regression", "Known-answer questions failing", "#00b894"),
          ("audit", "Hand audit: claims wrong or unsupported", "#f2a600")]


def now_utc() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def week(ts: str) -> str:
    d = dt.date.fromisoformat(ts[:10])
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def week_start(wk: str) -> dt.date:
    y, w = wk.split("-W")
    return dt.date.fromisocalendar(int(y), int(w), 1)


def record(recompute: Path | None, quotes: Path | None, support: Path | None,
           known_answers: Path | None = None, log: Path = ZT_LOG, now: str | None = None) -> list[dict]:
    now = now or now_utc()
    rows = []
    if recompute:
        d = json.loads(recompute.read_text(encoding="utf-8"))
        r, c = d.get("results", []), d.get("claims", [])
        bad = sum(x["verdict"] in RECOMPUTE_FAIL for x in r) + sum(x["verdict"] != "OK" for x in c)
        stale = sum(x["verdict"] == "STALE" for x in r)
        rows.append({"run_at_utc": now, "check": "recompute", "checked": len(r) + len(c),
                     "failed": bad, "unverified": 0, "detail": f"{stale} stale" if stale else ""})
    if quotes:
        q = json.loads(quotes.read_text(encoding="utf-8"))
        rows.append({"run_at_utc": now, "check": "quotes", "checked": len(q),
                     "failed": sum(x["verdict"] == "NOT_FOUND" for x in q),
                     "unverified": sum(x["verdict"] == "UNREACHABLE" for x in q), "detail": ""})
    if support:
        s = json.loads(support.read_text(encoding="utf-8"))
        rs = [x for n in s for x in n.get("rows", [])]
        todo = [n["note"] for n in s if n["status"] in ("MISSING", "STALE")]
        rows.append({"run_at_utc": now, "check": "support", "checked": len(rs),
                     "failed": sum(x["verdict"] != "OK" for x in rs), "unverified": len(todo),
                     "detail": f"{len(s)} note(s); not checked: {', '.join(todo)}" if todo
                     else f"{len(s)} note(s)"})
    if known_answers:
        k = json.loads(known_answers.read_text(encoding="utf-8"))
        scored = [r for r in k.get("rows", []) if r["verdict"] in ("PASS", "FAIL")]
        n_q = len(claims_report_questions())
        rows.append({"run_at_utc": now, "check": "known_answers", "checked": len(scored),
                     "failed": sum(r["verdict"] == "FAIL" for r in scored),
                     "unverified": n_q if k["status"] in ("MISSING", "STALE") else 0,
                     "detail": f"{k['status']}: {k.get('detail', '')}"})
    append_csv(log, ZT_FIELDS, rows)
    return rows


def claims_report_questions() -> dict:
    import tomllib
    q = ROOT / "claims" / "regression" / "questions.toml"
    return tomllib.loads(q.read_text(encoding="utf-8")).get("q", {}) if q.exists() else {}


def rate(a: int, b: int) -> float | None:
    return 100.0 * a / b if b else None


def series(claims_log, zt_log, reg_log, audit_dir) -> dict[str, dict]:
    """{key: {x(date): (rate %, numerator, denominator)}}"""
    out: dict[str, dict] = {k: {} for k, _, _ in SERIES}
    agg = defaultdict(lambda: [0, 0])
    for r in claims_log:
        if r["kind"] == "none":
            continue
        a = agg[week(r["logged_at_utc"])]
        a[1] += 1
        a[0] += failed(r)
    for wk, (f, n) in agg.items():
        out["claims"][week_start(wk)] = (rate(f, n), f, n)
    agg = defaultdict(lambda: [0, 0])
    for r in zt_log:
        if r["check"] not in ("recompute", "quotes", "support"):
            continue
        a = agg[week(r["run_at_utc"])]
        a[0] += int(r["failed"] or 0)
        a[1] += int(r["checked"] or 0)
    for wk, (f, n) in agg.items():
        out["checks"][week_start(wk)] = (rate(f, n), f, n)
    agg = defaultdict(lambda: [0, 0])
    for r in reg_log:
        if r["verdict"] in ("PASS", "FAIL"):
            a = agg[week(r["run_at_utc"])]
            a[1] += 1
            a[0] += r["verdict"] == "FAIL"
    for wk, (f, n) in agg.items():
        out["regression"][week_start(wk)] = (rate(f, n), f, n)
    for month, s in claims_report.audits(audit_dir).items():
        try:
            x = dt.date.fromisoformat(month + "-15")
        except ValueError:
            continue
        out["audit"][x] = (rate(s["missed"], s["audited"]), s["missed"], s["audited"])
    return out


def chart(data: dict[str, dict], path: Path, title: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(9, 4.6), dpi=150)
    ink, ink2, grid = "#1f1f1f", "#6b6b6b", "#e7e7e7"
    any_points = False
    for key, label, color in SERIES:
        pts = sorted((x, v[0]) for x, v in data[key].items() if v[0] is not None)
        if not pts:
            continue
        any_points = True
        xs, ys = zip(*pts)
        ax.plot(xs, ys, color=color, linewidth=2, marker="o", markersize=6,
                markeredgecolor="white", markeredgewidth=1.5, label=label)
        ax.annotate(f"{ys[-1]:.1f}%", (xs[-1], ys[-1]), xytext=(6, 0), textcoords="offset points",
                    va="center", fontsize=8, color=ink)
    ax.set_ylim(bottom=0)
    ax.set_ylabel("% failing (lower is better)", color=ink2, fontsize=9)
    ax.set_title(title, loc="left", color=ink, fontsize=11)
    ax.grid(axis="y", color=grid, linewidth=0.8)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(grid)
    ax.tick_params(colors=ink2, labelsize=8, length=0)
    if any_points:
        ax.legend(loc="upper left", bbox_to_anchor=(0, -0.12), ncol=2, frameon=False, fontsize=8,
                  labelcolor=ink)
        fig.autofmt_xdate()
    else:
        ax.text(0.5, 0.5, "No logged checks yet", ha="center", va="center", color=ink2,
                transform=ax.transAxes)
        ax.set_xticks([])
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def render(out_dir: Path, date: str, claims_log=None, zt_log=None, reg_log=None,
           audit_dir: Path = AUDITS) -> Path:
    claims_log = read_csv(LOG) if claims_log is None else claims_log
    zt_log = read_csv(ZT_LOG) if zt_log is None else zt_log
    reg_log = read_csv(REGRESSION_LOG) if reg_log is None else reg_log
    data = series(claims_log, zt_log, reg_log, audit_dir)
    png = out_dir / f"{date}.png"
    chart(data, png, f"Hallucination and check-failure rates, to {date}")

    def cell(key, x):
        v = data[key].get(x)
        return "" if v is None else ("n/a" if v[0] is None else f"{v[0]:.1f}% ({v[1]}/{v[2]})")

    lines = [f"# Hallucination report, {date}", "",
             "Computed by scripts/hallucination_report.py from claims/claims_log.csv, "
             "claims/zero_trust_log.csv, claims/regression_log.csv and claims/audits/. "
             "This is bookkeeping about the checks, not research.", "",
             f"![rates]({png.name})", "",
             "## Weekly rates (share failing; week starting Monday)", "",
             "| week | claims failing | recompute/quote/support failing | known-answer failing |",
             "|---|---|---|---|"]
    weeks = sorted(set(data["claims"]) | set(data["checks"]) | set(data["regression"]))
    for x in weeks:
        lines.append(f"| {x} | {cell('claims', x)} | {cell('checks', x)} | {cell('regression', x)} |")
    if not weeks:
        lines.append("| (none yet) | | | |")
    lines += ["", "## Hand audit (monthly)", "", "| month | audit misses |", "|---|---|"]
    for x in sorted(data["audit"]):
        lines.append(f"| {x.strftime('%Y-%m')} | {cell('audit', x)} |")
    if not data["audit"]:
        lines.append("| (none yet) | |")
    latest = {}
    for r in zt_log:
        latest[r["check"]] = r
    lines += ["", "## Latest run of each check", "",
              "| check | run at (UTC) | checked | failed | unverified | detail |", "|---|---|---|---|---|---|"]
    for k in ("recompute", "quotes", "support", "known_answers"):
        r = latest.get(k)
        lines.append(f"| {k} | {r['run_at_utc']} | {r['checked']} | {r['failed']} | {r['unverified']} | "
                     f"{r['detail']} |" if r else f"| {k} | never | | | | |")
    unverified = sum(int(r["unverified"] or 0) for r in latest.values())
    if unverified:
        lines += ["", f"{unverified} item(s) in the latest runs were UNVERIFIED (unreachable source or "
                      "session check missing or out of date). They are not counted as passed."]
    md = out_dir / f"{date}.md"
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return md


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    rec = sub.add_parser("record")
    rec.add_argument("--recompute", type=Path)
    rec.add_argument("--quotes", type=Path)
    rec.add_argument("--support", type=Path)
    rec.add_argument("--known-answers", type=Path)
    rec.add_argument("--log", type=Path, default=ZT_LOG)
    ren = sub.add_parser("render")
    ren.add_argument("--out-dir", type=Path, default=ROOT / "claims" / "reports" / "weekly")
    ren.add_argument("--date", default=dt.date.today().isoformat())
    args = ap.parse_args(argv)
    if args.cmd == "record":
        rows = record(args.recompute, args.quotes, args.support, args.known_answers, args.log)
        for r in rows:
            print(f"{r['check']}: {r['checked']} checked, {r['failed']} failed, {r['unverified']} unverified")
        return 0
    md = render(args.out_dir, args.date)
    print(f"hallucination_report: wrote {md} and {md.with_suffix('.png')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
