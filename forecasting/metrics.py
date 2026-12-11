"""Forecast accuracy metrics (docs/forecasting.md, part 3).

Input: a DataFrame of scored forecasts with columns model, target, horizon, point,
lo80, hi80, lo95, hi95, origin_period, actual, scale (the MASE denominator at the
forecast's origin) and optionally last (the value at the origin, for direction).
Headline (Tatu, 2026-12-08): MASE plus 80% interval coverage. MAPE is not used.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import stats

BENCHMARK = "naive"


def winkler(lo, hi, y, alpha):
    """Interval (Winkler) score for a central (1 - alpha) interval; lower is better."""
    width = hi - lo
    return width + (2 / alpha) * ((lo - y) * (y < lo) + (y - hi) * (y > hi))


def dm_test(e1: np.ndarray, e2: np.ndarray, h: int) -> float:
    """Diebold-Mariano test of equal squared-error loss, with the Harvey-Leybourne-
    Newbold small-sample correction and Student-t reference. Two-sided p-value;
    NaN when there are too few pairs."""
    d = np.asarray(e1, float) ** 2 - np.asarray(e2, float) ** 2
    n = len(d)
    if n < max(8, h + 2):
        return math.nan
    dbar = d.mean()
    # gamma_k = (1/n) sum (d_t - dbar)(d_{t-k} - dbar), as in docs/forecast-methods.md s7
    gamma = [np.sum((d[k:] - dbar) * (d[:n - k] - dbar)) / n for k in range(h)]
    var = (gamma[0] + 2 * sum(gamma[1:])) / n
    # Zero (or negative) long-run variance: the test is undefined. Floating-point
    # rounding leaves a constant d with a variance of order (1e-16 |d|)^2 rather than 0,
    # so compare against the scale of d: NaN when the relative spread of d is below ~1e-10.
    if var <= 1e-20 * max(float(np.mean(d ** 2)), np.finfo(float).tiny) / n:
        return math.nan
    stat = dbar / math.sqrt(var)
    stat *= math.sqrt((n + 1 - 2 * h + h * (h - 1) / n) / n)
    return float(2 * stats.t.sf(abs(stat), df=n - 1))


def summarise(df: pd.DataFrame, actual: str = "actual") -> pd.DataFrame:
    """One row per (target, model, horizon) with the metrics."""
    d = df.dropna(subset=[actual]).copy()
    d["err"] = d[actual] - d["point"]
    d["serr"] = d["err"] / d["scale"]
    d["in80"] = (d[actual] >= d["lo80"]) & (d[actual] <= d["hi80"])
    d["in95"] = (d[actual] >= d["lo95"]) & (d[actual] <= d["hi95"])
    d["w80"] = winkler(d["lo80"], d["hi80"], d[actual], 0.2)
    rows = []
    keys = ["target", "model", "horizon"]
    bench = d[d["model"] == BENCHMARK].set_index(["target", "horizon", "origin_period"])["err"]
    for (t, m, h), g in d.groupby(keys, sort=True):
        rmse = float(np.sqrt(np.mean(g["err"] ** 2)))
        b = bench.reindex(pd.MultiIndex.from_arrays(
            [g["target"], g["horizon"], g["origin_period"]])).to_numpy()
        ok = ~np.isnan(b)
        b_rmse = float(np.sqrt(np.mean(b[ok] ** 2))) if ok.any() else math.nan
        rows.append({
            "target": t, "model": m, "horizon": int(h), "n": len(g),
            "mase": float(g["serr"].abs().mean()),
            "cov80": float(g["in80"].mean()),
            "cov95": float(g["in95"].mean()),
            "me": float(g["err"].mean()),
            "mae": float(g["err"].abs().mean()),
            "rmse": rmse,
            "rel_rmse_vs_naive": rmse / b_rmse if b_rmse else math.nan,
            "width80": float((g["hi80"] - g["lo80"]).mean()),
            "winkler80": float(g["w80"].mean()),
            "dir_acc": (float((np.sign(g[actual] - g["last"])
                               == np.sign(g["point"] - g["last"])).mean())
                        if "last" in g else math.nan),
            "dm_p_vs_naive": (dm_test(g["err"].to_numpy()[ok], b[ok], int(h))
                              if m != BENCHMARK else math.nan),
        })
    return pd.DataFrame(rows)
