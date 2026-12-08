#!/usr/bin/env python3
"""Run one forecast round and append it to forecasts/log.csv.

    python scripts/run_forecasts.py [--force] [--dry-run]

For every target in forecasting/targets.toml: build the feature from its pinned
vintage, forecast every model (benchmarks, members, equal-weight ensemble) from the last
published quarter to the end of year + 3, and append one row per model and quarter.
Cadence (Tatu, 2026-12-08): monthly, by .github/workflows/forecast-monthly.yml. A round
is skipped when the input vintages are the same as the last logged round's (nothing new
to forecast from) unless --force.
All values are model output ([MODEL]).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from features import build, load_specs  # noqa: E402
from forecasting import log  # noqa: E402
from forecasting.models import ALL, forecast, mase_scale  # noqa: E402
from forecasting.targets import load_targets, target_periods  # noqa: E402

PRODUCED_BY = "scripts/run_forecasts.py"


def commit() -> str:
    r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip() or "unknown"


def make_rows(now: dt.datetime) -> list[dict]:
    targets, horizon = load_targets()
    specs = load_specs()
    built = {name: build(t["feature"], specs) for name, t in targets.items()}
    vint = ";".join(sorted({f"{y.attrs['series_id']}@{y.attrs['vintage']}"
                            for y in built.values()}))
    run_id = now.strftime("%Y-%m-%d") + "_" + hashlib.sha256(vint.encode()).hexdigest()[:8]
    sha = commit()
    rows = []
    for name, y in built.items():
        y = y.dropna()
        origin = y.index[-1]
        periods = target_periods(origin, horizon)
        fc = forecast(y, periods, ALL)
        scale = mase_scale(y)
        for model in ALL:
            for p, r in fc[model].iterrows():
                rows.append({
                    "run_id": run_id, "created_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "commit": sha, "model": model, "target": name,
                    "target_series": y.attrs["series_id"],
                    "target_select": json.dumps(y.attrs["select"], sort_keys=True),
                    "origin_period": str(origin), "target_period": str(p),
                    "horizon": (p - origin).n,
                    **{k: f"{r[k]:.4f}" for k in ("point", "lo80", "hi80", "lo95", "hi95")},
                    "last": f"{y.iloc[-1]:.4f}", "mase_scale": f"{scale:.6f}",
                    "input_vintages": vint, "produced_by": PRODUCED_BY,
                })
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    now = dt.datetime.now(dt.timezone.utc)
    rows = make_rows(now)
    old = log.read_rows()
    if old and not args.force:
        last_run = old[-1]["run_id"]
        last_v = {r["input_vintages"] for r in old if r["run_id"] == last_run}
        if last_v == {rows[0]["input_vintages"]}:
            print(f"run_forecasts: inputs unchanged since run {last_run}; nothing appended")
            return 0
    if any(r["run_id"] == rows[0]["run_id"] for r in old):
        print(f"run_forecasts: run {rows[0]['run_id']} already logged", file=sys.stderr)
        return 1
    bad = [e for r in rows for e in log.row_errors(r)]
    if bad:
        print("\n".join(sorted(set(bad))), file=sys.stderr)
        return 1
    if args.dry_run:
        print(f"run_forecasts: would append {len(rows)} rows (run {rows[0]['run_id']})")
        return 0
    log.append(rows)
    print(f"run_forecasts: appended {len(rows)} rows, run {rows[0]['run_id']}, "
          f"inputs {rows[0]['input_vintages']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
