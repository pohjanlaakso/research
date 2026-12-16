"""Round six (forecasting/competition/settings_r6.toml, approved by Tatu 2026-12-16):
MF-OSV, Q-OSV and the incumbent B1-CPB-L2 with full predictive quantiles (for CRPS).
A1 (bridge equations) is in forecasting/competition/bridge.py.

Every input comes from `at_origin` / the round-three and round-four variable builders, so
data published after the origin's cut-off never enter, and everything fitted (prior scales,
dummy levels, hyperparameters) is fitted inside the origin's window.
"""
from __future__ import annotations

import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

from forecasting.competition import models as M
from forecasting.competition import round3 as R
from forecasting.competition import round4 as R4
from forecasting.competition.data import _quarterly_mean, at_origin, cutoff
from forecasting.competition.mfosv import OSVBVAR, Prior, _ar1_sd, ess

ROOT = Path(__file__).resolve().parents[2]
S6 = tomllib.loads((ROOT / "forecasting" / "competition" / "settings_r6.toml").read_text())
MF = S6["models"]["MF-OSV"]
TARGETS = R.TARGETS                                    # target id -> variable
Q_VARS = ["x_vol", "m_vol", "x_p", "m_p", "d_imp", "rel_pm"]
M_VARS = ["fdem_cpb", "q_comp", "ip_fin", "world_trade", "price_x", "price_m"]
# variable order of the triangular factorisation: B1-CPB-L2's order, the price indices last
MF_ORDER = ["x_vol", "m_vol", "x_p", "m_p", "fdem_cpb", "q_comp", "ip_fin", "world_trade", "d_imp", "rel_pm",
            "price_x", "price_m"]
QUANTS = np.round(np.arange(0.01, 1.0, 0.01), 2)      # 99 levels for CRPS
START = pd.Period("2000Q1", freq="Q")


def _window_start(window: str, T: pd.Period) -> pd.Period:
    from forecasting.competition.backtest import _start
    s = _start(window, T)
    return START if s is None or s < START else s


# ----------------------------------------------------------------------------- MF data
def monthly_inputs(full, T: pd.Period, late: int = 0) -> pd.DataFrame:
    """Monthly log series of MF-OSV published by T's cut-off (+ `late` months)."""
    c = cutoff(T) - 1 + late
    out = {}
    for col, name in (("ip_fin", "ip_fin"), ("world_trade", "world_trade"), ("price_x", "price_x"),
                      ("price_m", "price_m"), ("reer", "q_comp")):
        s = full.m[col]
        s = s[s.index <= c - full.lags[col]].dropna()
        out[name] = -s if name == "q_comp" else s
    m = R.extra_data()["m"]
    w, _ = R.region_weights(T)
    reg = pd.DataFrame({r: m[f"mv_{r}"][m.index <= c - R._lag_of(full)] for r in R.REGIONS}).dropna()
    out["fdem_cpb"] = np.log((np.exp(reg) * pd.Series(w)).sum(axis=1)) - np.log(100.0)
    return pd.DataFrame(out)


def mf_panel(full, T: pd.Period, window: str, late: int = 0) -> tuple[pd.DataFrame, pd.Period]:
    """Monthly panel (rows = months, columns = MF_ORDER): monthly series where published,
    quarterly series in the third month of each quarter up to T, NaN elsewhere. Starts at
    the first quarter (>= the window start) in which every series is observed."""
    start = _window_start(window, T)
    o = at_origin(full, T, start)
    q = o.q[Q_VARS].loc[:T]
    mm = monthly_inputs(full, T, late)
    m0 = start.asfreq("M", "start")
    mm = mm[mm.index >= m0]
    # first quarter in which every series has data (monthly: all three months)
    first_q = max(q.dropna().index.min(),
                  *[pd.Period(mm[c].dropna().index.min(), freq="M").asfreq("Q") +
                    (0 if mm[c].dropna().index.min().month % 3 == 1 else 1) for c in M_VARS])
    end_m = max(T.asfreq("M", "end"), mm.dropna(how="all").index.max())
    months = pd.period_range(first_q.asfreq("M", "start"), end_m, freq="M")
    P = pd.DataFrame(np.nan, index=months, columns=MF_ORDER)
    for c in M_VARS:
        P[c] = mm[c].reindex(months)
    for c in Q_VARS:
        s = q[c].loc[first_q:]
        for qq, v in s.items():
            P.loc[qq.asfreq("M", "end"), c] = v
    return P, first_q


def mf_prior_inputs(P: pd.DataFrame, p: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Minnesota scales s_i (AR(1) residual sd in the window; quarterly series: AR(1) on the
    quarterly values / sqrt(3)), their quarterly scales, and the long-run dummy levels."""
    s, qs, yb = [], [], []
    for c in P.columns:
        x = P[c].to_numpy()
        if c in Q_VARS:
            xq = x[~np.isnan(x)]
            sd = _ar1_sd(xq)
            s.append(sd / np.sqrt(3)); qs.append(sd); yb.append(xq[0])
        else:
            s.append(_ar1_sd(x)); qs.append(_ar1_sd(x) * np.sqrt(3)); yb.append(np.nanmean(x[:p]))
    return np.array(s), np.array(qs), np.array(yb)


def quarter_paths(paths: np.ndarray, first_month: pd.Period, T: pd.Period) -> np.ndarray:
    """Average monthly paths (kept x months x n, months starting at first_month) into
    quarters T+1 .. T+H."""
    months = pd.period_range(first_month, periods=paths.shape[1], freq="M")
    out = []
    for s in range(1, M.H + 1):
        qq = T + s
        idx = [i for i, m in enumerate(months) if m.asfreq("Q") == qq]
        if len(idx) != 3:
            raise ValueError(f"quarter {qq} not fully covered by the monthly paths")
        out.append(paths[:, idx, :].mean(axis=1))
    return np.stack(out, axis=1)


def mf_osv(full, T: pd.Period, window: str, late: int = 0, draws: int | None = None,
           burn: int | None = None, thin: int | None = None, seed: int | None = None):
    """Quarterly predictive draws (kept x H x n, columns MF_ORDER) and diagnostics."""
    p = MF["lags_months"]
    P, first_q = mf_panel(full, T, window, late)
    s, qs, yb = mf_prior_inputs(P, p)
    model = OSVBVAR(P.to_numpy(), np.array([c in Q_VARS for c in P.columns]), p, s, yb, Prior(),
                    seed=MF["seed"] if seed is None else seed, q_scale=qs)
    last = P.index.max()
    first_fc = (T + 1).asfreq("M", "start")
    keep_from = max(0, (last - first_fc).n + 1)        # in-sample months of T+1 onward
    horizon = ((T + M.H).asfreq("M", "end") - last).n
    res = model.run(MF["draws"] if draws is None else draws, MF["burn"] if burn is None else burn,
                    MF["thin"] if thin is None else thin, horizon, keep_from)
    qp = quarter_paths(res.paths, first_fc, T)
    res.info["fc1_ess"] = {t: ess(qp[:, 0, MF_ORDER.index(v)]) for t, v in TARGETS.items()}
    op = res.info.get("outlier_prob")
    if op is not None:                                  # months where an outlier is more likely than not
        months = P.index[p:]
        res.info["outliers"] = {c: [str(months[t]) for t in np.where(op[:, i] > 0.5)[0]]
                                for i, c in enumerate(P.columns) if (op[:, i] > 0.5).any()}
    res.info.update({"first_quarter": str(first_q), "last_month": str(last), "months": len(P),
                     "t1_months_in_sample": keep_from})
    return qp, res.info


def q_osv(full, T: pd.Period, window: str, draws=None, burn=None, thin=None, seed=None):
    """Q-OSV: B1-CPB-L2's quarterly data (round4.variables, tails filled as the baseline)
    with the SVO shocks and priors; returns (kept x H x n) draws and diagnostics."""
    spec = R4.start_spec()
    start = _window_start(window, T)
    Z = R4.variables(full, T, start, spec["vars"])
    Z = M._contiguous_to_T(Z.dropna(), T, "Q-OSV")
    X = Z.to_numpy()
    p = spec["p"]
    s = np.array([_ar1_sd(X[:, i]) for i in range(X.shape[1])])
    yb = X[:p].mean(axis=0)
    pr = Prior(p_ab=(2.5, 37.5))
    model = OSVBVAR(X, np.zeros(X.shape[1], bool), p, s, yb, pr, seed=MF["seed"] if seed is None else seed)
    res = model.run(MF["draws"] if draws is None else draws, MF["burn"] if burn is None else burn,
                    MF["thin"] if thin is None else thin, M.H, 0)
    names = list(Z.columns)
    res.info["fc1_ess"] = {t: ess(res.paths[:, 0, names.index(v)]) for t, v in TARGETS.items()}
    res.info.update({"first_quarter": str(Z.index.min())})
    return res.paths, list(Z.columns), res.info


def b1_cpb_l2(full, T: pd.Period, window: str):
    """The incumbent, exactly as round four's start model, keeping its predictive draws."""
    spec = R4.start_spec()
    start = _window_start(window, T)
    Z = R4.variables(full, T, start, spec["vars"])
    Z = M._contiguous_to_T(Z.dropna(), T, "B1-CPB-L2")
    paths, info = R.bvar(Z, T, spec)
    return paths, list(Z.columns), info


def rows_from_paths(T, window, model, paths, names) -> list[tuple]:
    """(origin, window, target, model, step, period, median, q10, q90, q01..q99)."""
    out = []
    for tgt, var in TARGETS.items():
        g = paths[:, :, names.index(var)]
        qs = np.quantile(g, QUANTS, axis=0)             # 99 x H
        med = np.median(g, axis=0)
        for s in range(1, M.H + 1):
            out.append((str(T), window, tgt, model, s, str(T + s), float(med[s - 1]),
                        float(np.quantile(g[:, s - 1], 0.1)), float(np.quantile(g[:, s - 1], 0.9)),
                        *[float(v) for v in qs[:, s - 1]]))
    return out


COLS = (["origin", "window", "target", "model", "step", "period", "log_forecast", "q10", "q90"]
        + [f"p{int(round(q * 100)):02d}" for q in QUANTS])
