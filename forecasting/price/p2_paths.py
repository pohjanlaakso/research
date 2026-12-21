"""Forecast paths at the latest origin (2026Q3, expanding window) of the P2 round's
challengers next to the baseline, for the final report. Reads the same cached, sha-checked
forecasts as score_p2.py; runs no model. Records annual % changes (annual mean of
quarters; history from the pinned QNA vintage up to the origin) under price.p2.path.*.

    python forecasting/price/p2_paths.py
"""
from __future__ import annotations

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # before numpy
os.environ.setdefault("OMP_NUM_THREADS", "1")

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "scripts"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from forecasting.price import score_p2 as S  # noqa: E402

PRODUCED_BY = "forecasting/price/p2_paths.py"
ORIGIN = pd.Period("2026Q3", freq="Q")
YEARS = ["2026", "2027", "2028", "2029"]
MODELS = ["B1-CPB-L2", "BENCH", "A2", "C1", "E1", "R2FINAL", "A3"]


def annual_path(hist: pd.Series, fc: pd.Series, origin: pd.Period) -> pd.Series:
    """Annual % change of the annual mean of quarters: history up to and including the
    origin, then the forecast from origin + 1. Fails on a gap or overlap at the join."""
    h = hist.dropna().loc[:origin]
    if h.index.max() != origin:
        raise ValueError(f"history ends at {h.index.max()}, not at the origin {origin}")
    fc = fc.sort_index()
    want = pd.period_range(origin + 1, periods=len(fc), freq="Q")
    if list(fc.index) != list(want):
        raise ValueError("forecast periods are not origin+1, origin+2, ... without gaps")
    s = pd.concat([h, fc])
    if s.index.has_duplicates or list(s.index) != list(pd.period_range(s.index.min(), s.index.max(), freq="Q")):
        raise ValueError("quarters are not contiguous")
    ann = s.groupby(s.index.year).mean()
    return ann.pct_change() * 100


def paths() -> dict:
    S.check_settings_frozen()
    bt = S.forecasts("expanding")
    bt = bt[bt["origin"] == ORIGIN]
    lv = S.levels()
    out = {}
    for m in MODELS:
        for tgt, hist in lv.items():
            f = bt[(bt["model"] == m) & (bt["target"] == tgt)]
            if f.empty:
                continue
            fc = pd.Series(np.exp(f["log_forecast"].to_numpy()), index=pd.PeriodIndex(f["period"], freq="Q"))
            g = annual_path(hist, fc, ORIGIN)
            for y in YEARS:
                out[(m, tgt, y)] = float(g.loc[int(y)])
    return out


def main() -> None:
    from datalayer import record
    for (m, tgt, y), v in paths().items():
        if math.isnan(v):
            continue
        record(f"price.p2.path.{m}.{tgt}.{y}.pct", v, series_id=S.SERIES,
               transform=f"annual mean of quarterly levels, % change on previous year; history to {ORIGIN}, then the model's expanding-window forecast from origin {ORIGIN} (prices of A2, C1, E1, R2FINAL, A3 implied as value / volume)",
               units="percent", period=y, produced_by=PRODUCED_BY, kind="model", rtol=S.RTOL)
    print("recorded")


if __name__ == "__main__":
    main()
