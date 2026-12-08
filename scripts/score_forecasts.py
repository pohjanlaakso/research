#!/usr/bin/env python3
"""Score logged forecasts against the first and the latest release.

    python scripts/score_forecasts.py

For every row of forecasts/log.csv whose target quarter is now published:
  actual_latest  value in the currently pinned vintage
  actual_first   value in the earliest vintage in data/raw/ that contains the quarter
                 (older vintages stay in data/raw/MANIFEST.sha256 after each promotion)
Writes forecasts/scores.csv (one row per logged forecast with both errors) and
forecasts/score_summary.csv (forecasting/metrics.py, once per truth). Both files are
regenerated on every run; scores are re-derivable from data/raw/. Model output ([MODEL]).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from datalayer import get, load_vintage  # noqa: E402
from datalayer.load import manifest  # noqa: E402
from features.pipeline import select  # noqa: E402
from forecasting import log  # noqa: E402
from forecasting.metrics import summarise  # noqa: E402

SCORES = ROOT / "forecasts" / "scores.csv"
SUMMARY = ROOT / "forecasts" / "score_summary.csv"


def vintages_of(series_id: str) -> list[str]:
    s = get(series_id)
    prefix = f"{s.source}/{series_id}/"
    vs = {Path(k).name.split(".")[0] for k in manifest() if k.startswith(prefix)
          and not k.endswith(".meta.json")}
    if s.pinned:
        vs.add(s.vintage)
    return sorted(vs)


def main() -> int:
    rows = log.read_rows()
    cache: dict[tuple[str, str, str], pd.Series] = {}

    def series(sid: str, v: str, sel: str) -> pd.Series:
        if (sid, v, sel) not in cache:
            cache[(sid, v, sel)] = select(load_vintage(sid, v), json.loads(sel)).dropna()
        return cache[(sid, v, sel)]

    out = []
    for r in rows:
        sid, sel, tp = r["target_series"], r["target_select"], pd.Period(r["target_period"], freq="Q")
        vs = vintages_of(sid)
        latest = series(sid, get(sid).vintage, sel)
        if tp not in latest.index:
            continue
        first = next(series(sid, v, sel)[tp] for v in vs if tp in series(sid, v, sel).index)
        out.append({**{k: r[k] for k in ("run_id", "model", "target", "origin_period",
                                         "target_period", "horizon")},
                    **{k: float(r[k]) for k in log.NUMERIC},
                    "actual_first": first, "actual_latest": float(latest[tp])})
    df = pd.DataFrame(out, columns=["run_id", "model", "target", "origin_period",
                                    "target_period", "horizon", *log.NUMERIC,
                                    "actual_first", "actual_latest"])
    df.to_csv(SCORES, index=False, float_format="%.6g")
    parts = []
    for truth in ("first", "latest"):
        if df.empty:
            break
        d = df.rename(columns={"mase_scale": "scale", f"actual_{truth}": "actual"})
        s = summarise(d)
        s.insert(0, "truth", f"{truth} release")
        parts.append(s)
    summary = pd.concat(parts) if parts else pd.DataFrame(columns=["truth", "target", "model",
                                                                   "horizon", "n", "mase", "cov80"])
    summary.to_csv(SUMMARY, index=False, float_format="%.6g")
    print(f"score_forecasts: {len(df)} of {len(rows)} logged forecasts have outcomes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
