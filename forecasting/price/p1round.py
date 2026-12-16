"""P1 price round (forecasting/price/settings_p1.toml, registered 2026-12-16 before this file).

Two challengers for Finland's export and import price deflators:

- PTECM: pass-through error-correction model. Long run with price homogeneity
  (Engle-Granger static OLS, theta in [0, 1]); short run with the lagged gap
  (alpha <= 0), own lag, competitors' prices, own costs, the exchange rate, energy and
  non-fuel commodities.
- P1: Freystätter (2003) as the restricted case: theta = 1, only the gap, own lag and
  the exchange rate.

Everything is estimated per origin T on the window's data published by T's cut-off.

    python forecasting/price/p1round.py [expanding|rolling ...]   # writes forecasts/price/p1_<window>.csv
"""
from __future__ import annotations

import sys
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import datalayer  # noqa: E402

SETTINGS = ROOT / "forecasting" / "price" / "settings_p1.toml"
OUT = ROOT / "forecasts" / "price"
CUTOFF_MONTHS = 2            # settings.toml [backtest] cutoff_months_after_quarter
EST_START = pd.Period("2000Q1", freq="Q")
STEPS = 13
N_PATHS = 500
TARGETS = {"FI_EXP_PRICE_SA": "px", "FI_IMP_PRICE_SA": "pm"}
MONTHLY = ("w_usd", "f_usd", "n_usd", "neer")
QUARTERLY_THROUGH_T = ("px", "pm", "d", "ulc", "usd_per_eur")


def settings() -> dict:
    return tomllib.loads(SETTINGS.read_text())


# ----------------------------------------------------------------------------- data
@dataclass
class Full:
    q: pd.DataFrame          # quarterly logs, final vintage (px, pm, d, ulc, usd_per_eur)
    m: pd.DataFrame          # monthly logs (w_usd, f_usd, n_usd, neer)
    lags: dict               # monthly release lag in months, from the pinned vintage


def _qser(d: pd.DataFrame, **sel) -> pd.Series:
    for k, v in sel.items():
        d = d[d[k] == v]
    idx = pd.PeriodIndex([str(p).replace("-", "") for p in d["period"]], freq="Q")
    return pd.Series(d["value"].to_numpy(float), index=idx).sort_index()


def _mser(d: pd.DataFrame, **sel) -> pd.Series:
    for k, v in sel.items():
        d = d[d[k] == v]
    idx = pd.PeriodIndex([str(p).replace("M", "-") for p in d["period"]], freq="M")
    return pd.Series(d["value"].to_numpy(float), index=idx).sort_index()


def _vintage_month(sid: str) -> pd.Period:
    reg = tomllib.loads((ROOT / "data" / "series.toml").read_text())["series"]
    return pd.Period(reg[sid]["vintage"][:7], freq="M")


@lru_cache(maxsize=1)
def full_data() -> Full:
    def qna(sid, item, code):
        d = datalayer.load(sid)
        d = d[(d["taloustoimi_1_20180101"] == item) & (d["contentscode"] == code)]
        return pd.Series(d["value"].to_numpy(float),
                         index=pd.PeriodIndex(d["period"], freq="Q")).sort_index()

    q = pd.DataFrame({
        "px": np.log(qna("FI_QNA_EXP_Q", "P6K", "kausitcp")) - np.log(qna("FI_QNA_EXP_Q", "P6K", "kausitvv2015")),
        "pm": np.log(qna("FI_QNA_IMP_Q", "P7R", "kausitcp")) - np.log(qna("FI_QNA_IMP_Q", "P7R", "kausitvv2015")),
        "d": np.log(qna("FI_QNA_DEMAND_Q", "B1GMH", "kausitcp")) - np.log(qna("FI_QNA_DEMAND_Q", "B1GMH", "kausitvv2015")),
    })
    g = datalayer.load("FI_EUROSTAT_NAQ_GDP_Q")
    e = datalayer.load("FI_EUROSTAT_NAQ_EMP_Q")
    d1 = _qser(g, na_item="D1", unit="CP_MEUR", s_adj="SCA")
    y = _qser(g, na_item="B1GQ", unit="CLV15_MEUR", s_adj="SCA")
    sal = _qser(e, na_item="SAL_DC", unit="THS_PER", nace_r2="TOTAL", s_adj="SCA")
    emp = _qser(e, na_item="EMP_DC", unit="THS_PER", nace_r2="TOTAL", s_adj="SCA")
    q["ulc"] = np.log(d1 / sal) - np.log(y / emp)
    q["usd_per_eur"] = np.log(_qser(datalayer.load("EA_EUROSTAT_EURUSD_Q"), statinfo="AVG", currency="USD"))

    cpb = datalayer.load("WORLD_CPB_WTM_M")
    eer = datalayer.load("FI_BIS_EER_M")
    m = pd.DataFrame({
        "w_usd": _mser(cpb, code="xgz_i1_pdmi_sn"),
        "f_usd": _mser(cpb, code="hfl_w1_pdmi_nn"),
        "n_usd": _mser(cpb, code="hpr_w1_pdmi_nn"),
        "neer": _mser(eer, EER_TYPE="N", EER_BASKET="B"),
    })
    m = np.log(m)
    vint = {"w_usd": "WORLD_CPB_WTM_M", "f_usd": "WORLD_CPB_WTM_M", "n_usd": "WORLD_CPB_WTM_M",
            "neer": "FI_BIS_EER_M"}
    lags = {c: max(0, (_vintage_month(s) - m[c].dropna().index.max()).n - 1) for c, s in vint.items()}
    return Full(q=q, m=m, lags=lags)


def cutoff(T: pd.Period) -> pd.Period:
    return T.asfreq("M", how="end") + CUTOFF_MONTHS


def _quarterly_mean(s: pd.Series) -> pd.Series:
    s = s.dropna()
    grp = s.groupby(s.index.asfreq("Q"))
    out = grp.mean()[grp.count() == 3]
    out.index = pd.PeriodIndex(out.index, freq="Q")
    return out


def at_origin(full: Full, T: pd.Period) -> pd.DataFrame:
    """Quarterly panel of everything published by T's cut-off. Columns may end before T
    (ragged edge); nothing after T is kept."""
    T = pd.Period(T, freq="Q")
    c = cutoff(T) - 1
    q = full.q.loc[:T, list(QUARTERLY_THROUGH_T)].copy()
    for col in MONTHLY:
        s = full.m[col]
        s = s[s.index <= c - full.lags[col]]
        q[col] = _quarterly_mean(s).reindex(q.index)
    q["w"] = q["w_usd"] - q["usd_per_eur"]
    q["f"] = q["f_usd"] - q["usd_per_eur"]
    q["n"] = q["n_usd"] - q["usd_per_eur"]
    q["e"] = -q["neer"]
    return q[["px", "pm", "d", "ulc", "w", "f", "n", "e"]]


# ----------------------------------------------------------------------------- estimation
def _ols(y: np.ndarray, X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    return b, y - X @ b


def long_run(p: pd.Series, a: pd.Series, b: pd.Series) -> tuple[float, float]:
    """p = mu + theta a + (1 - theta) b, i.e. (p - b) = mu + theta (a - b); theta in [0, 1]."""
    df = pd.concat([p - b, a - b], axis=1).dropna()
    y, x = df.iloc[:, 0].to_numpy(), df.iloc[:, 1].to_numpy()
    X = np.column_stack([np.ones_like(x), x])
    (mu, theta), _ = _ols(y, X)
    if not 0.0 <= theta <= 1.0:
        theta = float(np.clip(theta, 0.0, 1.0))
        mu = float(np.mean(y - theta * x))
    return float(mu), float(theta)


@dataclass
class ShortRun:
    names: list[str]       # regressor names after the constant
    coef: np.ndarray       # constant first
    resid: pd.Series


def short_run(dp: pd.Series, regs: pd.DataFrame) -> ShortRun:
    """OLS of dp on a constant and regs, with the coefficient on 'ecm' restricted <= 0
    (dropped, i.e. set to 0, if the OLS value is positive)."""
    df = pd.concat([dp.rename("y"), regs], axis=1).dropna()
    names = list(regs.columns)
    X = np.column_stack([np.ones(len(df)), df[names].to_numpy()])
    b, u = _ols(df["y"].to_numpy(), X)
    if "ecm" in names and b[1 + names.index("ecm")] > 0:
        keep = [n for n in names if n != "ecm"]
        X2 = np.column_stack([np.ones(len(df)), df[keep].to_numpy()])
        b2, u = _ols(df["y"].to_numpy(), X2)
        b = np.zeros(len(names) + 1)
        b[0] = b2[0]
        for i, n in enumerate(keep):
            b[1 + names.index(n)] = b2[1 + i]
    return ShortRun(names=names, coef=b, resid=pd.Series(u, index=df.index))


def ar1_growth(level: pd.Series) -> tuple[float, float, pd.Series]:
    """AR(1) with a constant in quarterly log growth: (c, phi, residuals)."""
    g = level.dropna().diff().dropna()
    df = pd.concat([g.rename("y"), g.shift(1).rename("x")], axis=1).dropna()
    X = np.column_stack([np.ones(len(df)), df["x"].to_numpy()])
    (c, phi), u = _ols(df["y"].to_numpy(), X)
    return float(c), float(phi), pd.Series(u, index=df.index)


# ----------------------------------------------------------------------------- one origin
DRIVERS_AR = ("w", "f", "n", "ulc", "d")


@dataclass
class Fitted:
    model: str
    T: pd.Period
    q: pd.DataFrame                  # window data, observed
    lr: dict                         # side -> (mu, theta)
    sr: dict                         # side -> ShortRun
    ar: dict                         # driver -> (c, phi, resid)
    de_resid: pd.Series              # demeaned exchange-rate changes (random-walk shocks)


def _cx(ulc: pd.Series, pm: pd.Series) -> pd.Series:
    return 0.6 * ulc + 0.4 * pm


def _regs(model: str, side: str, q: pd.DataFrame, ecm: pd.Series) -> pd.DataFrame:
    p = q["px"] if side == "x" else q["pm"]
    r = {"ecm": ecm.shift(1), "dp1": p.diff().shift(1)}
    if model == "PTECM":
        c = _cx(q["ulc"], q["pm"]) if side == "x" else q["d"]
        r.update({"dw0": q["w"].diff(), "dw1": q["w"].diff().shift(1), "dc0": c.diff(),
                  "de0": q["e"].diff(), "df0": q["f"].diff(), "dn0": q["n"].diff()})
    else:
        r["de0"] = q["e"].diff()
    return pd.DataFrame(r)


def _ecm(model: str, side: str, q: pd.DataFrame, lr: tuple[float, float]) -> pd.Series:
    mu, theta = lr
    if side == "m":
        return q["pm"] - mu - theta * q["w"] - (1 - theta) * q["d"]
    cx = _cx(q["ulc"], q["pm"])
    return q["px"] - mu - theta * cx - (1 - theta) * q["w"]


def fit(model: str, panel: pd.DataFrame, T: pd.Period, start: pd.Period) -> Fitted:
    q = panel.loc[start:T]
    lr, sr = {}, {}
    for side in ("m", "x"):
        if model == "PTECM":
            if side == "m":
                lr[side] = long_run(q["pm"], q["w"], q["d"])
            else:
                lr[side] = long_run(q["px"], _cx(q["ulc"], q["pm"]), q["w"])
        else:   # P1: theta = 1, gap demeaned within the window
            gap = (q["pm"] - q["w"]) if side == "m" else (q["px"] - _cx(q["ulc"], q["pm"]))
            lr[side] = (float(gap.dropna().mean()), 1.0)
        ecm = _ecm(model, side, q, lr[side])
        p = q["px"] if side == "x" else q["pm"]
        sr[side] = short_run(p.diff(), _regs(model, side, q, ecm))
    ar = {k: ar1_growth(q[k]) for k in DRIVERS_AR}
    de = q["e"].diff().dropna()
    return Fitted(model=model, T=T, q=q, lr=lr, sr=sr, ar=ar, de_resid=de - de.mean())


def _extend(f: Fitted, shocks: dict | None) -> pd.DataFrame:
    """Window data extended to T + STEPS: drivers by AR(1) in growth (e random walk),
    prices by the short-run equations. shocks[k][h] adds to the growth at horizon h
    (h indexes the quarters after each series' last observation)."""
    T = f.T
    idx = pd.period_range(f.q.index[0], T + STEPS, freq="Q")
    z = f.q.reindex(idx).copy()
    for k in DRIVERS_AR + ("e",):
        last = z[k].loc[:T].last_valid_index()
        h = 0
        for t in pd.period_range(last + 1, T + STEPS, freq="Q"):
            if k == "e":
                g = 0.0
            else:
                c, phi, _ = f.ar[k]
                g = c + phi * (z.at[t - 1, k] - z.at[t - 2, k])
            if shocks is not None:
                g += shocks[k][h]
            z.at[t, k] = z.at[t - 1, k] + g
            h += 1
    for side in ("m", "x"):      # import first: the export cost uses the import price path
        col = "pm" if side == "m" else "px"
        last = z[col].loc[:T].last_valid_index()
        h = 0
        for t in pd.period_range(last + 1, T + STEPS, freq="Q"):
            sr = f.sr[side]
            sub = z.loc[t - 2:t]
            ecm = _ecm(f.model, side, sub, f.lr[side])
            regs = _regs(f.model, side, sub, ecm).loc[t]
            g = sr.coef[0] + float(np.dot(sr.coef[1:], regs[sr.names].to_numpy(float)))
            if shocks is not None:
                g += shocks[side][h]
            z.at[t, col] = z.at[t - 1, col] + g
            h += 1
    return z


def forecast(model: str, panel: pd.DataFrame, T: pd.Period, start: pd.Period,
             rng: np.random.Generator) -> list[dict]:
    f = fit(model, panel, T, start)
    point = _extend(f, None)
    # joint bootstrap by quarter of every residual series (settings [models.PTECM] interval)
    res = pd.DataFrame({"m": f.sr["m"].resid, "x": f.sr["x"].resid, "e": f.de_resid,
                        **{k: f.ar[k][2] for k in DRIVERS_AR}}).dropna()
    paths = {tgt: np.empty((N_PATHS, STEPS)) for tgt in TARGETS}
    H = STEPS + 4                  # drivers may start up to a few quarters before T
    for i in range(N_PATHS):
        draw = res.iloc[rng.integers(0, len(res), size=H)]
        shocks = {k: draw[k].to_numpy() for k in res.columns}
        z = _extend(f, shocks)
        for tgt, col in TARGETS.items():
            paths[tgt][i] = z[col].loc[T + 1:T + STEPS].to_numpy()
    rows = []
    for tgt, col in TARGETS.items():
        q10, q90 = np.quantile(paths[tgt], [0.1, 0.9], axis=0)
        for s in range(1, STEPS + 1):
            rows.append({"origin": str(T), "target": tgt, "model": model, "step": s,
                         "period": str(T + s), "log_forecast": float(point.at[T + s, col]),
                         "q10": float(q10[s - 1]), "q90": float(q90[s - 1])})
    return rows


# ----------------------------------------------------------------------------- backtest
def window_start(window: str, T: pd.Period) -> pd.Period:
    if window == "expanding":
        return EST_START
    return max(EST_START, T - (int(settings()["round"]["rolling_quarters"]) - 1))


def _origin_rows(args) -> list[dict]:
    window, T = args
    full = full_data()
    panel = at_origin(full, T)
    rows = []
    for k, model in enumerate(settings()["round"]["challengers"]):
        rng = np.random.default_rng([T.year, T.quarter, k, 0 if window == "expanding" else 1])
        for r in forecast(model, panel, T, window_start(window, T), rng):
            rows.append({"window": window, **r})
    return rows


def backtest(window: str, workers: int = 4) -> pd.DataFrame:
    o0, o1 = settings()["round"]["origins"]
    jobs = [(window, T) for T in pd.period_range(o0, o1, freq="Q")]
    if workers > 1:
        from multiprocessing import Pool
        with Pool(workers) as pool:
            parts = pool.map(_origin_rows, jobs)
    else:
        parts = [_origin_rows(j) for j in jobs]
    rows = [r for part in parts for r in part]
    cols = ["origin", "window", "target", "model", "step", "period", "log_forecast", "q10", "q90"]
    return pd.DataFrame(rows)[cols]


def main(argv: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for window in argv or ["expanding", "rolling"]:
        bt = backtest(window)
        bt.to_csv(OUT / f"p1_{window}.csv", index=False, float_format="%.17g")
        print(f"wrote {OUT / f'p1_{window}.csv'}: {len(bt)} rows")


if __name__ == "__main__":
    main(sys.argv[1:])
