"""Scores, head-to-head tests and the real-time combination from a backtest CSV
(settings.toml [test], [combination]).

Loss of model k at origin T and step s: |Y_{T+s} - exp(f)| / scale_T, with Y the
published level and scale_T = forecasting.models.mase_scale of the level series up to T.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import stats

from forecasting.competition.models import _S, TARGETS
from forecasting.models import mase_scale

FIT_RTOL = 1e-4   # Tatu 2026-12-14: model figures must recompute to four decimals (relative)

GROUPS = {"nowcast": [1, 2], "short": [3, 4, 5], "medium": list(range(6, 14))}
MEMBERS = ["B1", "B2", "B3", "C3", "D1", "D2", "D3", "E1"]
MIN_PAST = int(_S["combination"]["min_past_errors"])


def attach_outcomes(bt: pd.DataFrame, full, start_of=None) -> pd.DataFrame:
    """start_of(T) gives the estimation window's first quarter (rolling window): the
    MASE scale is then computed on the window only (review round 3, F1)."""
    bt = bt.copy()
    bt["origin"] = pd.PeriodIndex(bt["origin"], freq="Q")
    bt["period"] = pd.PeriodIndex(bt["period"], freq="Q")
    out = []
    for tgt, col in TARGETS.items():
        lvl = np.exp(full.q[col].dropna())
        d = bt[bt["target"] == tgt].copy()
        d["outcome"] = d["period"].map(lambda p: lvl.get(p, np.nan))
        scales = {T: mase_scale(lvl.loc[(start_of(T) if start_of else None):T])
                  for T in d["origin"].unique()}
        d["scale"] = d["origin"].map(scales)
        d["forecast"] = np.exp(d["log_forecast"])
        d["loss"] = (d["outcome"] - d["forecast"]).abs() / d["scale"]
        out.append(d)
    return pd.concat(out, ignore_index=True)


def combine(sc: pd.DataFrame, members=MEMBERS, min_past=MIN_PAST) -> pd.DataFrame:
    """Real-time equal-weight combination (mean of member levels). At origin T and step
    s, member k is in if its mean loss over forecasts for step s with outcome published
    by T beats the benchmark's on the same forecasts; with fewer than min_past such
    forecasts every member is in. If no member beats the benchmark, the combination is
    the benchmark (design v5 section 4: only models that beat it enter)."""
    rows = []
    for (tgt, T, s), g in sc[sc["model"].isin(members + ["BENCH"])].groupby(["target", "origin", "step"]):
        past = sc[(sc["target"] == tgt) & (sc["step"] == s) & (sc["period"] <= T)
                  & sc["outcome"].notna()]
        if past["origin"].nunique() >= min_past:
            ml = past.groupby("model")["loss"].mean()
            chosen = [m for m in members if m in ml and ml[m] < ml.get("BENCH", np.inf)]
            if not chosen:         # no model beats the benchmark: the benchmark is the forecast
                chosen = ["BENCH"]
        else:
            chosen = list(members)
        f = g[g["model"].isin(chosen)]["forecast"].mean()
        r = g.iloc[0].copy()
        r["model"] = "FINAL"; r["forecast"] = f; r["log_forecast"] = math.log(f)
        r["loss"] = abs(r["outcome"] - f) / r["scale"] if pd.notna(r["outcome"]) else np.nan
        r["members"] = "+".join(chosen)
        rows.append(r)
    return pd.DataFrame(rows)


def group_loss(sc: pd.DataFrame, model: str, tgt: str, group: str) -> pd.Series:
    steps = GROUPS[group]
    d = sc[(sc["model"] == model) & (sc["target"] == tgt) & (sc["step"].isin(steps))]
    w = d.pivot_table(index="origin", columns="step", values="loss")
    w = w.reindex(columns=steps).dropna()
    return w.mean(axis=1)


def dm_one_sided(d: np.ndarray, hmax: int) -> tuple[float, float, int]:
    """One-sided DM (H1: mean d < 0), Newey-West lag hmax-1 with 1/n autocovariances,
    HLN correction with h' = hmax, Student-t with n-1 df. Returns (stat, p, n)."""
    d = np.asarray(d, float)
    n = len(d)
    if n < max(8, hmax + 2):
        return math.nan, math.nan, n
    dbar = d.mean()
    gam = [np.sum((d[k:] - dbar) * (d[:n - k] - dbar)) / n for k in range(hmax)]
    var = (gam[0] + 2 * sum((1 - k / hmax) * gam[k] for k in range(1, hmax))) / n
    if var <= 1e-20 * max(1.0, float(np.mean(d * d))):   # degenerate long-run variance
        return math.nan, math.nan, n
    stat = dbar / math.sqrt(var) * math.sqrt((n + 1 - 2 * hmax + hmax * (hmax - 1) / n) / n)
    return float(stat), float(stats.t.cdf(stat, df=n - 1)), n


def compare(sc: pd.DataFrame, chal: str, inc: str, tgt: str, group: str) -> dict:
    a, b = group_loss(sc, chal, tgt, group), group_loss(sc, inc, tgt, group)
    idx = a.index.intersection(b.index).sort_values()
    stat, p, n = dm_one_sided((a[idx] - b[idx]).to_numpy(), max(GROUPS[group]))
    return {"stat": stat, "p_value": p, "n": n, "mean_diff": float((a[idx] - b[idx]).mean()),
            "loss_challenger": float(a[idx].mean()), "loss_incumbent": float(b[idx].mean()),
            "first": str(idx[0]) if len(idx) else None, "last": str(idx[-1]) if len(idx) else None}
