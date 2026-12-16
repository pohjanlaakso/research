"""Scores the P1 price round (forecasting/price/settings_p1.toml) and records the results.

    python forecasting/price/score_p1.py

Re-runs this round's backtest from the pinned data (p1round.backtest), checks it against
forecasts/price/p1_<window>.csv (the committed copy), and reads the cached opponent
forecasts in forecasts/price/opponents/ (sha256 checked against the settings), attaches the
published outcomes of the pinned vintage, and records under price.p1.*:

- the 24 registered tests (H-1301..H-1324): one-sided DM-HLN p-value, Holm-adjusted p and
  the decision, on the expanding window and the decision origins;
- MASE ratios to each opponent, per target and group, expanding and rolling (reported);
- PTECM vs P1 (reported), 80% interval coverage, and the holdout ratios (reported).
"""
from __future__ import annotations

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # before numpy (docs/forecast-methods.md section 3)
os.environ.setdefault("OMP_NUM_THREADS", "1")

import hashlib
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "scripts"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from forecasting.price import p1round as P  # noqa: E402

PRODUCED_BY = "forecasting/price/score_p1.py"
OPP = ROOT / "forecasts" / "price" / "opponents"
RTOL = 1e-4      # Tatu 2026-12-14: model figures recompute to four decimals (relative)
SERIES = ["FI_QNA_EXP_Q", "FI_QNA_IMP_Q", "FI_QNA_DEMAND_Q", "WORLD_CPB_WTM_M",
          "EA_EUROSTAT_EURUSD_Q", "FI_EUROSTAT_NAQ_GDP_Q", "FI_EUROSTAT_NAQ_EMP_Q", "FI_BIS_EER_M"]


def mase_scale(y: pd.Series) -> float:
    d = y.dropna().diff().abs().dropna()
    return float(d.mean())


def dm_one_sided(d: np.ndarray, hmax: int) -> tuple[float, float, int]:
    """As forecasting/competition/evaluate.py (PR #30): one-sided DM (H1: mean d < 0),
    Newey-West lag hmax-1 with 1/n autocovariances, HLN with h' = hmax, t(n-1)."""
    d = np.asarray(d, float)
    n = len(d)
    if n < max(8, hmax + 2):
        return math.nan, math.nan, n
    dbar = d.mean()
    gam = [np.sum((d[k:] - dbar) * (d[:n - k] - dbar)) / n for k in range(hmax)]
    var = (gam[0] + 2 * sum((1 - k / hmax) * gam[k] for k in range(1, hmax))) / n
    if var <= 1e-20 * max(1.0, float(np.mean(d * d))):
        return math.nan, math.nan, n
    stat = dbar / math.sqrt(var) * math.sqrt((n + 1 - 2 * hmax + hmax * (hmax - 1) / n) / n)
    return float(stat), float(stats.t.cdf(stat, df=n - 1)), n


def _read_opponent(name: str, window: str) -> pd.DataFrame:
    s = P.settings()
    fname = s["round"]["opponent_files"][name].replace("<window>", window)
    path = OPP / fname
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    if sha != s["opponents"][fname]:
        raise ValueError(f"{path}: sha256 {sha} differs from the registered one")
    d = pd.read_csv(path)
    return d[(d["model"] == name) & d["target"].isin(P.TARGETS)]


CSV_ATOL = 1e-9


def fresh_backtest(window: str) -> pd.DataFrame:
    """The challengers' forecasts recomputed from data/raw/, checked against the committed
    CSV (a stale CSV or a changed p1round.py fails here)."""
    new = P.backtest(window)
    old = pd.read_csv(ROOT / "forecasts" / "price" / f"p1_{window}.csv")
    cols = ["log_forecast", "q10", "q90"]
    same = (len(new) == len(old)
            and (new[["origin", "target", "model", "step"]].astype(str).to_numpy()
                 == old[["origin", "target", "model", "step"]].astype(str).to_numpy()).all()
            and np.allclose(new[cols].to_numpy(float), old[cols].to_numpy(float), rtol=0, atol=CSV_ATOL))
    if not same:
        raise ValueError(f"forecasts/price/p1_{window}.csv differs from a fresh backtest: rerun p1round.py")
    return new


def check_settings_frozen() -> None:
    """settings_p1.toml must still have the sha256 that every registered hypothesis froze."""
    import re
    sha = hashlib.sha256(P.SETTINGS.read_bytes()).hexdigest()
    for hid in hypothesis_ids().values():
        files = list((ROOT / "hypotheses").glob(f"{hid}-*.md"))
        m = re.search(r"settings_p1\.toml sha256 ([0-9a-f]{64})", files[0].read_text()) if len(files) == 1 else None
        if m is None or m.group(1) != sha:
            raise ValueError(f"{hid}: settings_p1.toml sha256 {sha} is not the registered one")


def scored(window: str) -> pd.DataFrame:
    check_settings_frozen()
    full = P.full_data()
    s = P.settings()["round"]
    own = fresh_backtest(window)
    bt = pd.concat([own] + [_read_opponent(o, window) for o in P.settings()["round"]["opponents"]],
                   ignore_index=True)
    bt["origin"] = pd.PeriodIndex(bt["origin"], freq="Q")
    bt["period"] = pd.PeriodIndex(bt["period"], freq="Q")
    bt = bt[(bt["origin"] >= pd.Period(s["origins"][0], freq="Q"))
            & (bt["origin"] <= pd.Period(s["origins"][1], freq="Q"))]
    levels = {tgt: np.exp(full.q[col].dropna()) for tgt, col in P.TARGETS.items()}
    return score_frame(bt, levels, window, int(s["rolling_quarters"]))


def score_frame(bt: pd.DataFrame, levels: dict, window: str, rolling_quarters: int) -> pd.DataFrame:
    """Loss of each forecast row: |outcome - forecast| in levels over the origin's MASE scale
    (in-sample mean absolute quarterly change up to the origin, over the estimation window),
    and whether the outcome lies inside the 10-90% interval."""
    out = []
    for tgt, lvl in levels.items():
        d = bt[bt["target"] == tgt].copy()
        d["outcome"] = d["period"].map(lambda p: lvl.get(p, np.nan))
        start = (lambda T: None) if window == "expanding" else \
            (lambda T: T - (rolling_quarters - 1))
        scales = {T: mase_scale(lvl.loc[start(T):T]) for T in d["origin"].unique()}
        d["scale"] = d["origin"].map(scales)
        d["forecast"] = np.exp(d["log_forecast"])
        d["loss"] = (d["outcome"] - d["forecast"]).abs() / d["scale"]
        d["inside"] = (d["outcome"] >= np.exp(d["q10"])) & (d["outcome"] <= np.exp(d["q90"]))
        out.append(d)
    return pd.concat(out, ignore_index=True)


def group_loss(sc: pd.DataFrame, model: str, tgt: str, steps: list[int], origins) -> pd.Series:
    d = sc[(sc["model"] == model) & (sc["target"] == tgt) & sc["step"].isin(steps)
           & sc["origin"].isin(origins)]
    w = d.pivot_table(index="origin", columns="step", values="loss").reindex(columns=steps).dropna()
    return w.mean(axis=1)


def _origins(key: str) -> pd.PeriodIndex:
    a, b = P.settings()["round"][key]
    return pd.period_range(a, b, freq="Q")


def compare(sc, chal, opp, tgt, steps, origins) -> dict:
    a, b = group_loss(sc, chal, tgt, steps, origins), group_loss(sc, opp, tgt, steps, origins)
    idx = a.index.intersection(b.index).sort_values()
    stat, p, n = dm_one_sided((a[idx] - b[idx]).to_numpy(), max(steps))
    return {"stat": stat, "p": p, "n": n, "ratio": float(a[idx].mean() / b[idx].mean()) if n else math.nan}


def hypothesis_ids() -> dict:
    """(challenger, opponent, target, group) -> H id, in the generator's order."""
    s = P.settings()["round"]
    out, n = {}, 1300
    for c in s["challengers"]:
        for o in s["opponents"]:
            for t in s["targets"]:
                for g in s["groups"]:
                    n += 1
                    out[(c, o, t, g)] = f"H-{n:04d}"
    return out


def results() -> dict:
    from family_pvalues import holm
    s = P.settings()
    r, alpha = s["round"], float(s["test"]["alpha"])
    dec, hold = _origins("decision_origins"), _origins("holdout_origins")
    pd_dec = "decision origins {}-{}".format(*r["decision_origins"])
    pd_hold = "holdout origins {}-{}".format(*r["holdout_origins"])
    res = {}
    sc = {w: scored(w) for w in r["windows"]}
    tests = {}
    for (c, o, t, g), hid in hypothesis_ids().items():
        tests[hid] = compare(sc["expanding"], c, o, t, r["groups"][g], dec)
    # every registered test stays in the family; an untestable one counts as p = 1
    ps = {h: (1.0 if math.isnan(v["p"]) else v["p"]) for h, v in tests.items()}
    adj = holm(ps)
    for hid, v in tests.items():
        res[f"price.p1.{hid}.p_value"] = (v["p"], "one-sided DM-HLN p-value, expanding window, decision origins", "p-value", pd_dec)
        res[f"price.p1.{hid}.dm_stat"] = (v["stat"], "DM-HLN statistic (negative: challenger lower loss)", "statistic", pd_dec)
        res[f"price.p1.{hid}.n"] = (v["n"], "number of decision origins in the test", "count", pd_dec)
        res[f"price.p1.{hid}.p_holm"] = (adj[hid], f"Holm-adjusted p within the family p1-price-round ({len(ps)} tests; untestable counted as p = 1)", "p-value", pd_dec)
        res[f"price.p1.{hid}.beats"] = (int(adj[hid] < alpha), f"1 if Holm-adjusted p < {alpha}", "flag", pd_dec)
    for w in r["windows"]:
        for c in r["challengers"]:
            for o in r["opponents"] + (["P1"] if c == "PTECM" else []):
                for t in r["targets"]:
                    for g, steps in r["groups"].items():
                        v = compare(sc[w], c, o, t, steps, dec)
                        res[f"price.p1.{w}.{c}_vs_{o}.{t}.{g}.ratio"] = (
                            v["ratio"], f"MASE {c} / MASE {o}, decision origins, {w} window", "ratio", pd_dec)
                        if w == "expanding" and o != "P1":
                            hv = compare(sc[w], c, o, t, steps, hold)
                            if hv["n"]:
                                res[f"price.p1.holdout.{c}_vs_{o}.{t}.{g}.ratio"] = (
                                    hv["ratio"], f"MASE {c} / MASE {o}, holdout origins (scored once)", "ratio", pd_hold)
                                res[f"price.p1.holdout.{c}_vs_{o}.{t}.{g}.n"] = (
                                    hv["n"], "number of holdout origins with every outcome of the group published", "count", pd_hold)
    e = sc["expanding"]
    for m in r["challengers"] + r["opponents"]:
        for t in r["targets"]:
            d = e[(e["model"] == m) & (e["target"] == t) & e["origin"].isin(dec) & e["outcome"].notna()]
            if len(d) and d["q10"].notna().all():
                res[f"price.p1.expanding.{m}.{t}.coverage80"] = (
                    float(d["inside"].mean()), "share of outcomes inside the 10-90% interval, all steps, decision origins", "share", pd_dec)
    return res


def main() -> None:
    from datalayer import record
    for rid, (val, transform, units, period) in results().items():
        if isinstance(val, float) and math.isnan(val):
            continue
        record(rid, float(val), series_id=SERIES, transform=transform, units=units,
               period=period, produced_by=PRODUCED_BY, kind="model",
               rtol=None if units in ("count", "flag") else RTOL)
    print("recorded")


if __name__ == "__main__":
    main()
