"""Round three: B1 variants (forecasting/competition/settings_r3.toml, approved by Tatu
2026-12-15). Targets: export and import volume, export and import price (log implicit
deflators). Every variant is fitted inside each window on `at_origin` data only.

`bvar()` generalises models.b1: the same Normal-inverse-Wishart dummy-observation
estimation, pandemic scaling and posterior simulation, with a choice of long-run prior
(B1's sum-of-coefficients + single-unit-root, or Giannone-Lenza-Primiceri's prior for the
long run), an optional deterministic trend, and optional conditioning of step 1 on the
ragged edge. With prior="b1" and nothing else it reproduces models.b1 (tested).
"""
from __future__ import annotations

import json
import math
import tomllib
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import optimize, stats

import datalayer
from forecasting.competition import models as M
from forecasting.competition.data import (BIS_PUBLICATION_LAG, _month, _quarterly_mean,
                                          at_origin, cutoff)

ROOT = Path(__file__).resolve().parents[2]
S3 = tomllib.loads((ROOT / "forecasting" / "competition" / "settings_r3.toml").read_text())
TARGETS = {"FI_EXP_VOL_SA": "x_vol", "FI_IMP_VOL_SA": "m_vol",
           "FI_EXP_PRICE_SA": "x_p", "FI_IMP_PRICE_SA": "m_p"}
REGIONS = ["e6", "us", "gb", "jp", "cn", "a3", "r2", "a5", "t1", "l1", "f3"]
B1_VARS = M.B1_VARS + M.IMPORT_DRIVER_VARS          # x_vol m_vol x_p m_p fdem q_comp ip_fin world_trade d_imp rel_pm
EDGE = ["fdem", "ip_fin", "world_trade", "q_comp", "d_imp", "rel_pm"]
MONTHLY_B1 = {"fdem", "ip_fin", "world_trade", "q_comp"}


# ----------------------------------------------------------------------------- extra data
@lru_cache(maxsize=1)
def extra_data() -> dict:
    """CPB regional volumes and prices, HWWI commodity prices (log, monthly), the BIS broad
    weights of all of Finland's partners by period, the GDP deflator (log, quarterly) and,
    once pinned, the euro-dollar rate."""
    cpb = datalayer.load("WORLD_CPB_WTM_M")

    def ser(code):
        d = cpb[cpb["code"] == code]
        s = pd.Series(d["value"].to_numpy(float), index=[_month(p) for p in d["period"]])
        return np.log(s.groupby(level=0).last().sort_index())

    m = {f"mv_{r}": ser(f"mgz_{r}_qnmi_sn") for r in REGIONS}
    m.update({f"xp_{r}": ser(f"xgz_{r}_pdmi_sn") for r in REGIONS})
    m.update({f"mp_{r}": ser(f"mgz_{r}_pdmi_sn") for r in REGIONS})
    m["energy_usd"] = ser("hfl_w1_pdmi_nn")
    m["commod_usd"] = ser("hpr_w1_pdmi_nn")
    eurusd = None
    reg = tomllib.loads((ROOT / "data" / "series.toml").read_text())["series"]
    if reg.get("EA_EUROSTAT_EURUSD_M", {}).get("vintage"):
        e = datalayer.load("EA_EUROSTAT_EURUSD_M")
        s = pd.Series(e["value"].to_numpy(float), index=[_month(p) for p in e["period"]])
        eurusd = np.log(s.groupby(level=0).last().sort_index())
    m = pd.DataFrame(m)
    # region weights: BIS broad weights of every partner of Finland, summed by CPB region
    w = datalayer.load("BIS_EER_WEIGHTS_BROAD")
    w = w[w["eer_for"] == "FI"]
    c = S3["models"]["B1-CPB"]
    of = {iso: r for r in REGIONS for iso in c[f"region_{r}"]}
    bis = {}
    for per in w["period"].unique():
        end = int(str(per).split("_")[1])
        ww = w[w["period"] == per].set_index("weight_on")["value"].astype(float)
        reg_w = {r: 0.0 for r in REGIONS}
        dropped = {}
        for iso, v in ww.items():
            if iso in of:
                reg_w[of[iso]] += v
            elif v > 0:
                dropped[iso] = float(v)
        tot = sum(reg_w.values())
        bis[end] = ({r: x / tot for r, x in reg_w.items()}, dropped)
    # GDP deflator (published SA)
    d = datalayer.load("FI_QNA_DEMAND_Q")

    def qna(code):
        x = d[(d["taloustoimi_1_20180101"] == "B1GMH") & (d["contentscode"] == code)]
        return pd.Series(x["value"].to_numpy(float), index=pd.PeriodIndex(x["period"], freq="Q")).sort_index()
    yed = np.log(qna("kausitcp")) - np.log(qna("kausitvv2015"))
    return {"m": m, "bis": bis, "yed": yed, "eurusd": eurusd}


def _lag_of(full) -> int:
    return full.lags["world_trade"]            # CPB release lag, as B1's world trade


def region_weights(T: pd.Period) -> tuple[dict, dict]:
    bis = extra_data()["bis"]
    years = [y for y in bis if y + BIS_PUBLICATION_LAG <= T.year]
    if not years:
        return {r: 1 / len(REGIONS) for r in REGIONS}, {}
    return bis[max(years)]


def _cpb_quarterly(full, T: pd.Period, prefix: str) -> pd.Series:
    """log( sum_r w_r * exp(z_r) ) of a CPB regional panel, quarterly means of complete
    quarters published by T's cut-off, weights published by T."""
    m = extra_data()["m"]
    c = cutoff(T) - 1 - _lag_of(full)
    w, _ = region_weights(T)
    cols = {r: _quarterly_mean(m[f"{prefix}_{r}"][m.index <= c]) for r in REGIONS}
    q = pd.DataFrame(cols).dropna()
    return np.log((np.exp(q) * pd.Series(w)).sum(axis=1))


def _usd_quarterly(full, T: pd.Period, col: str) -> pd.Series:
    m = extra_data()["m"]
    c = cutoff(T) - 1 - _lag_of(full)
    return _quarterly_mean(m[col][m.index <= c])


def _eurusd_quarterly(T: pd.Period) -> pd.Series:
    e = extra_data()["eurusd"]
    if e is None:
        raise RuntimeError("EA_EUROSTAT_EURUSD_M is not pinned: B1-EXT and B1-ALL cannot run")
    reg = tomllib.loads((ROOT / "data" / "series.toml").read_text())["series"]
    last = e.dropna().index.max()
    lag = max(0, (pd.Period(reg["EA_EUROSTAT_EURUSD_M"]["vintage"][:7], freq="M") - last).n - 1)
    return _quarterly_mean(e[e.index <= cutoff(T) - 1 - lag])


# ----------------------------------------------------------------------------- variables
SPECS = {
    "B1":       {"vars": B1_VARS, "prior": "b1", "p": 4},
    "B1-L2":    {"vars": B1_VARS, "prior": "b1", "p": 2},
    "B1-RE":    {"vars": B1_VARS, "prior": "b1", "p": 4, "ragged": True},
    "B1-TOT":   {"vars": [v if v != "m_p" else "tot" for v in B1_VARS], "prior": "b1", "p": 4},
    "B1-CPB":   {"vars": [v if v != "fdem" else "fdem_cpb" for v in B1_VARS], "prior": "b1", "p": 4,
                 "start": "2000Q1"},
    "B1-EXT":   {"vars": [v for v in B1_VARS if v != "rel_pm"] + ["cxd", "cmd", "energy", "commod", "yed", "exr"],
                 "prior": "b1", "p": 4, "start": "2000Q1"},
    # round three step b (settings_r3b.toml): variants of the new incumbent B1-CPB
    "B1-CPB-L2": {"vars": [v if v != "fdem" else "fdem_cpb" for v in B1_VARS], "prior": "b1", "p": 2,
                  "start": "2000Q1"},
    "B1-CPB-EXT": {"vars": [v if v != "fdem" else "fdem_cpb" for v in B1_VARS if v != "rel_pm"]
                   + ["cxd", "cmd", "energy", "commod", "yed", "exr"], "prior": "b1", "p": 4, "start": "2000Q1"},
    "B1-PLR":   {"vars": B1_VARS, "prior": "plr", "p": 4,
                 "H": (["x_vol - fdem", "m_vol - d_imp", "x_p - m_p", "rel_pm", "q_comp", "fdem - world_trade"],
                       ["world_trade", "m_p", "d_imp", "ip_fin"])},
    "B1-PLR-D": {"vars": B1_VARS, "prior": "plr", "p": 4, "trend": True,
                 "H": (["x_vol - fdem", "m_vol - d_imp", "x_p - m_p", "rel_pm", "q_comp", "fdem - world_trade"],
                       ["world_trade", "m_p", "d_imp", "ip_fin"])},
    "B1-ALL":   {"vars": ["x_vol", "m_vol", "x_p", "tot", "fdem_cpb", "q_comp", "ip_fin", "world_trade", "d_imp",
                          "cxd", "cmd", "energy", "commod", "yed", "exr"],
                 "prior": "plr", "p": 4, "start": "2000Q1",
                 "H": (["x_vol - fdem_cpb", "m_vol - d_imp", "tot", "x_p - tot - yed", "q_comp",
                        "fdem_cpb - world_trade", "x_p - cxd", "x_p - tot - cmd"],
                       ["world_trade", "d_imp", "ip_fin", "yed", "energy", "commod", "exr"])},
}


def variables(full, T: pd.Period, start: pd.Period | None, names: list[str]) -> pd.DataFrame:
    """Quarterly log variables of a variant, published by T's cut-off, inside the window;
    indicator tails filled to T as B1 does (models.fill_edge)."""
    o = at_origin(full, T, start)
    q = o.q.copy()
    if "tot" in names:
        q["tot"] = q["x_p"] - q["m_p"]
    if "fdem_cpb" in names:
        # settings_r3 [models.B1-CPB]: log( sum_r w_r M_r / 100 ), indices 2021 = 100
        q["fdem_cpb"] = _cpb_quarterly(full, T, "mv").reindex(q.index) - np.log(100.0)
    if {"cxd", "cmd", "energy", "commod", "exr"} & set(names):
        exr = _eurusd_quarterly(T).reindex(q.index)
        q["exr"] = exr
        q["cxd"] = _cpb_quarterly(full, T, "xp").reindex(q.index) - exr
        q["cmd"] = _cpb_quarterly(full, T, "mp").reindex(q.index) - exr
        q["energy"] = _usd_quarterly(full, T, "energy_usd").reindex(q.index) - exr
        q["commod"] = _usd_quarterly(full, T, "commod_usd").reindex(q.index) - exr
    if "yed" in names:
        q["yed"] = extra_data()["yed"].reindex(q.index)
    edge = [c for c in names if c in EDGE or c in ("fdem_cpb", "cxd", "cmd", "energy", "commod", "exr")]
    q = M.fill_edge(q, edge, T)
    return q[names].loc[:T]


def ragged_edge(full, T: pd.Period, start, names: list[str]) -> dict:
    """Quarter T+1 values of B1's monthly variables from the months of T+1 published by T's
    cut-off (mean of the published months); only variables with at least one month."""
    c = cutoff(T) - 1
    months = pd.period_range((T + 1).asfreq("M", "start"), (T + 1).asfreq("M", "end"), freq="M")
    out = {}

    def part(col):
        s = full.m[col]
        s = s[(s.index <= c - full.lags[col]) & s.index.isin(months)].dropna()
        return float(s.mean()) if len(s) else None

    if "ip_fin" in names and (v := part("ip_fin")) is not None:
        out["ip_fin"] = v
    if "world_trade" in names and (v := part("world_trade")) is not None:
        out["world_trade"] = v
    if "q_comp" in names and (v := part("reer")) is not None:
        out["q_comp"] = -v
    if "fdem" in names:
        o = at_origin(full, T, start)
        vals = {p: part(f"ip_{p.lower()}") for p in M_PARTNERS()}
        if all(v is not None for v in vals.values()):
            from forecasting.competition.data import PARTNERS
            wts = o.bis or {p: 1 / len(PARTNERS) for p in PARTNERS}
            out["fdem"] = float(np.log(sum(wts[p] * np.exp(vals[p]) for p in PARTNERS)))
    return out


def M_PARTNERS():
    from forecasting.competition.data import PARTNERS
    return PARTNERS


def _expr(expr: str, names: list[str]) -> np.ndarray:
    """Row of H from a linear expression in the variable names ('x_vol - fdem', 'x_p - tot - yed')."""
    row = np.zeros(len(names))
    sign = 1.0
    for tok in expr.replace("-", " - ").replace("+", " + ").split():
        if tok == "-":
            sign = -1.0
        elif tok == "+":
            sign = 1.0
        else:
            row[names.index(tok)] += sign
            sign = 1.0
    return row


def h_matrix(spec: dict, names: list[str]) -> np.ndarray:
    st, tr = spec["H"]
    Hm = np.vstack([_expr(e, names) for e in st + tr])
    if Hm.shape != (len(names), len(names)) or abs(np.linalg.det(Hm)) < 1e-10:
        raise ValueError(f"H is not square and invertible for {names}")
    return Hm


# ----------------------------------------------------------------------------- BVAR
def _gamma_logpdf(x: float, mode: float, sd: float) -> float:
    """Gamma density with the given mode and standard deviation (shape k > 1, scale t:
    mode = (k - 1) t, sd^2 = k t^2)."""
    # solve k from (k-1)^2 / k = mode^2 / sd^2
    r = (mode / sd) ** 2
    k = (2 + r + math.sqrt((2 + r) ** 2 - 4)) / 2
    t = mode / (k - 1)
    return float(stats.gamma.logpdf(x, a=k, scale=t))


def _mn_dummies(Y0, sig, p, lam, k_extra=0):
    """B1's Minnesota, covariance and flat-constant dummies (models._dummies without the
    sum-of-coefficients and single-unit-root blocks), with k_extra trailing zero columns."""
    n = Y0.shape[1]
    k = n * p + 1
    Yd, Xd = [], []
    y = np.zeros((n * p, n)); x = np.zeros((n * p, k))
    y[:n] = np.diag(sig) / lam
    for l in range(p):
        x[l * n:(l + 1) * n, l * n:(l + 1) * n] = np.diag(sig) * (l + 1) / lam
    Yd.append(y); Xd.append(x)
    Yd.append(np.diag(sig)); Xd.append(np.zeros((n, k)))
    y = np.zeros((1, n)); x = np.zeros((1, k)); x[0, -1] = 1e-4
    Yd.append(y); Xd.append(x)
    Yd, Xd = np.vstack(Yd), np.vstack(Xd)
    if k_extra:
        Xd = np.hstack([Xd, np.zeros((Xd.shape[0], k_extra))])
    return Yd, Xd


def _plr_dummies(Y0, p, Hm, phi, k_extra=0):
    """Prior for the long run, eq. (3.8) of ECB WP 2132: per row i of H, one observation
    with y = y_{-1} = ... = y_{-p} = (H_i. ybar0 / phi_i) [H^-1]_.i and zero on the constant."""
    n = Y0.shape[1]
    ybar = Y0[:p].mean(axis=0)
    Hi = np.linalg.inv(Hm)
    Yd = np.vstack([(Hm[i] @ ybar) / phi[i] * Hi[:, i] for i in range(n)])
    Xd = np.hstack([np.tile(Yd, (1, p)), np.zeros((n, 1 + k_extra))])
    return Yd, Xd


def bvar(Z: pd.DataFrame, T: pd.Period, spec: dict, draws: int | None = None,
         cond: dict | None = None) -> tuple[np.ndarray, dict]:
    """Posterior predictive draws (draws x H x n) of a variant; Z is the window's data up
    to T (complete, contiguous)."""
    draws = M.DRAWS if draws is None else draws
    p = spec["p"]
    Zv = Z.to_numpy()
    names = list(Z.columns)
    n = Zv.shape[1]
    Y, X = M._lag(Zv, p)
    idx = Z.index[p:]
    trend = bool(spec.get("trend"))
    if trend:
        tau = np.arange(p, len(Zv), dtype=float)[:, None]       # quarters since the window start
        X = np.hstack([X, tau])
    # round four (settings_r4_b3.toml V27): impulse dummies for given quarters in place of the
    # pandemic variance scaling; zero outside their quarter and over the forecast horizon
    pulses = [pd.Period(q, freq="Q") for q in spec.get("pulses", [])]
    pulses = [q for q in pulses if q in set(idx)]
    if pulses:
        X = np.hstack([X, np.column_stack([(idx == q).astype(float) for q in pulses])])
    sig = np.array([np.std(np.diff(Zv[:, i]) - np.diff(Zv[:, i]).mean(), ddof=1) for i in range(n)])
    pand = idx.max() >= M.PANDEMIC + 2 and idx.min() < M.PANDEMIC and not spec.get("no_scaling")
    plr = spec["prior"] == "plr"
    Hm = h_matrix(spec, names) if plr else None
    k_extra = (1 if trend else 0) + len(pulses)
    PULSE_SD = 10.0       # loose prior on each pulse coefficient: N(0, PULSE_SD^2 Sigma)

    def unpack(v):
        v = list(v)
        lam = math.exp(v.pop(0))
        if plr:
            hyp = {"phi": np.exp(np.array(v[:n]))}
            v = v[n:]
        else:
            hyp = {"mu": math.exp(v.pop(0)), "delta": math.exp(v.pop(0))}
        if trend:
            hyp["kappa"] = math.exp(v.pop(0))
        theta = (math.exp(v[0]), math.exp(v[1]), math.exp(v[2]), 1 / (1 + math.exp(-v[3]))) if pand else (1, 1, 1, 0)
        return lam, hyp, theta

    def dummies(lam, hyp):
        if not plr:
            Yd, Xd = M._dummies(Zv, sig, p, lam, hyp["mu"], hyp["delta"])
            if k_extra:
                Xd = np.hstack([Xd, np.zeros((Xd.shape[0], k_extra))])
        else:
            Ya, Xa = _mn_dummies(Zv, sig, p, lam, k_extra)
            Yb, Xb = _plr_dummies(Zv, p, Hm, hyp["phi"], k_extra)
            Yd, Xd = np.vstack([Ya, Yb]), np.vstack([Xa, Xb])
        if trend:
            xr = np.zeros((1, Xd.shape[1])); xr[0, X.shape[1] - k_extra] = 1 / hyp["kappa"]
            Yd, Xd = np.vstack([Yd, np.zeros((1, n))]), np.vstack([Xd, xr])
        for j in range(len(pulses)):
            xr = np.zeros((1, Xd.shape[1])); xr[0, X.shape[1] - len(pulses) + j] = 1 / PULSE_SD
            Yd, Xd = np.vstack([Yd, np.zeros((1, n))]), np.vstack([Xd, xr])
        return Yd, Xd

    def obj(v):
        lam, hyp, theta = unpack(v)
        Yd, Xd = dummies(lam, hyp)
        try:
            ll = M._logml(Y, X, Yd, Xd, M._scale(idx, theta))[0]
        except np.linalg.LinAlgError:
            return 1e10
        if plr:   # posterior mode of the hyperparameters (appendix C of ECB WP 2132)
            ll += _gamma_logpdf(lam, 0.2, 0.4) + sum(_gamma_logpdf(f, 1.0, 1.0) for f in hyp["phi"])
        return -ll if np.isfinite(ll) else 1e10

    v0 = [math.log(0.2)] + ([0.0] * n if plr else [0.0, 0.0]) + ([math.log(1e-3)] if trend else []) \
        + ([math.log(3), math.log(2), math.log(1.5), 0.0] if pand else [])
    nh = n if plr else 2
    bounds = [(math.log(1e-3), math.log(10))] * (1 + nh) + ([(math.log(1e-8), math.log(10))] if trend else []) \
        + ([(0, math.log(50))] * 3 + [(-5, 5)] if pand else [])
    res = optimize.minimize(obj, v0, method="L-BFGS-B", bounds=bounds,
                            options={"ftol": 1e-13, "gtol": 1e-7, "eps": 1e-6, "maxiter": 3000})
    if not res.success:
        alt = optimize.minimize(obj, res.x, method="Powell", bounds=bounds,
                                options={"xtol": 1e-6, "ftol": 1e-10, "maxfev": 40000})
        if alt.fun < res.fun:
            res = alt
    lam, hyp, theta = unpack(res.x)
    Yd, Xd = dummies(lam, hyp)
    s = M._scale(idx, theta)
    _, XtX, B, Sm, nu = M._logml(Y, X, Yd, Xd, s)

    rng = np.random.default_rng(M.SEED)
    from scipy.stats import invwishart
    Sig = invwishart.rvs(df=nu, scale=Sm, size=draws, random_state=rng)
    XtXi = np.linalg.inv(XtX)
    Lx = np.linalg.cholesky((XtXi + XtXi.T) / 2)
    fut_s = M._scale(pd.period_range(T + 1, periods=M.H, freq="Q"), theta)
    k = X.shape[1]
    ci = [names.index(c) for c in (cond or {})]
    cv = np.array([cond[c] for c in (cond or {})])
    ui = [i for i in range(n) if i not in ci]
    paths = np.empty((draws, M.H, n))
    for d in range(draws):
        Ls = np.linalg.cholesky(Sig[d])
        Bd = B + Lx @ rng.standard_normal((k, n)) @ Ls.T
        hist = list(Zv[-p:])
        for h in range(M.H):
            x = np.concatenate([hist[-l - 1] for l in range(p)] + [[1.0]] + ([[len(Zv) + h]] if trend else [])
                               + [np.zeros(len(pulses))])
            mu = x @ Bd
            e = fut_s[h] * (Ls @ rng.standard_normal(n))
            if h == 0 and ci:
                # condition step 1 on the ragged edge: Gaussian conditional given the observed block
                Sg = fut_s[h] ** 2 * Sig[d]
                K = Sg[np.ix_(ui, ci)] @ np.linalg.inv(Sg[np.ix_(ci, ci)])
                Cu = Sg[np.ix_(ui, ui)] - K @ Sg[np.ix_(ci, ui)]
                z = np.empty(n)
                z[ci] = cv
                z[ui] = mu[ui] + K @ (cv - mu[ci]) + np.linalg.cholesky((Cu + Cu.T) / 2) @ rng.standard_normal(len(ui))
            else:
                z = mu + e
            hist.append(z)
            paths[d, h] = z
    info = {"lambda": lam, **{k_: (v.tolist() if isinstance(v, np.ndarray) else v) for k_, v in hyp.items()},
            "theta": theta, "opt_success": bool(res.success)}
    return paths, info


def target_paths(paths: np.ndarray, names: list[str]) -> dict:
    """Posterior-median paths and 10th/90th percentiles of the four round-three targets."""
    g = {c: paths[:, :, names.index(c)] for c in ("x_vol", "m_vol", "x_p")}
    g["m_p"] = paths[:, :, names.index("m_p")] if "m_p" in names else g["x_p"] - paths[:, :, names.index("tot")]
    return {t: (np.median(g[c], 0), np.quantile(g[c], 0.1, 0), np.quantile(g[c], 0.9, 0))
            for t, c in TARGETS.items()}


def origin_r3(full, T: pd.Period, window: str, model: str) -> tuple[list[tuple], dict]:
    from forecasting.competition.backtest import _start
    spec = SPECS[model]
    start = _start(window, T)
    if spec.get("start"):
        s0 = pd.Period(spec["start"], freq="Q")
        start = s0 if start is None or start < s0 else start
    names = spec["vars"]
    Z = variables(full, T, start, names)
    Z = M._contiguous_to_T(Z.dropna(), T, model)
    cond = ragged_edge(full, T, start, names) if spec.get("ragged") else None
    paths, info = bvar(Z, T, spec, cond=cond)
    rows = []
    for tgt, (med, lo, hi) in target_paths(paths, names).items():
        for s in range(1, M.H + 1):
            rows.append((str(T), window, tgt, model, s, str(T + s), float(med[s - 1]),
                         float(lo[s - 1]), float(hi[s - 1])))
    info["ragged"] = sorted(cond) if cond else []
    if "fdem_cpb" in names:                 # settings_r3: unmapped BIS partners, per origin
        info["bis_dropped"] = region_weights(T)[1]
    return rows, info


def bench_r3(full, T: pd.Period, window: str) -> list[tuple]:
    """The univariate benchmark ensemble (settings.toml [models.BENCH]) on the two price
    targets, fitted inside the window."""
    from forecasting.competition.backtest import _start
    start = _start(window, T)
    o = at_origin(full, T, start)
    rows = []
    for tgt in ("FI_EXP_PRICE_SA", "FI_IMP_PRICE_SA"):
        y = np.exp(o.q[TARGETS[tgt]].loc[:T].dropna())
        periods = pd.period_range(T + 1, periods=M.H, freq="Q")
        f = M.uni_forecast(y, periods, ("ar", "arima", "ets", "ensemble"))["ensemble"]
        lo = f.get("lo80", f["point"]); hi = f.get("hi80", f["point"])
        for s in range(1, M.H + 1):
            rows.append((str(T), window, tgt, "BENCH", s, str(T + s), float(np.log(f["point"].iloc[s - 1])),
                         float(np.log(lo.iloc[s - 1])), float(np.log(hi.iloc[s - 1]))))
    return rows


# ----------------------------------------------------------------------------- backtest
OUT = ROOT / "forecasts" / "competition"
COLS = ["origin", "window", "target", "model", "step", "period", "log_forecast", "q10", "q90"]


def _one(args):
    T, window, models, *rest = args
    bench = rest[0] if rest else True
    import warnings
    warnings.simplefilter("ignore")
    from forecasting.competition.data import full_data
    full = full_data()
    rows, infos = (bench_r3(full, T, window) if bench else []), {}
    for m in models:
        r, info = origin_r3(full, T, window, m)
        rows += r
        infos[m] = info
    return T, rows, infos


def runnable() -> list[str]:
    """B1 and the registered variants whose data are pinned (B1-EXT and B1-ALL need the
    euro-dollar rate)."""
    out = ["B1", *S3["round3"]["variants"]]
    if extra_data()["eurusd"] is not None:
        # settings_r3: B1-EXT and B1-ALL run only after their hypotheses are registered
        hyp = ROOT / "hypotheses"
        out += [v for v in S3["round3"]["variants_after_data"]
                if any(hyp.glob(f"H-*-r3-{v.lower()}-vs-b1*.md"))]
    return out


def runnable_r3b() -> list[str]:
    """Round three step b's registered variants whose data are pinned and whose hypotheses
    exist (settings_r3b.toml)."""
    r = tomllib.loads((ROOT / "forecasting" / "competition" / "settings_r3b.toml").read_text())["round3b"]
    out = list(r["variants"])
    if extra_data()["eurusd"] is not None:
        out += r["variants_after_data"]
    return [v for v in out if any((ROOT / "hypotheses").glob(f"H-*-r3b-{v.lower()}-vs-*.md"))]


def run(window: str, workers: int = 4, verbose: bool = False, step: str = "r3") -> pd.DataFrame:
    from concurrent.futures import ProcessPoolExecutor
    from forecasting.competition.backtest import library_versions, origins
    from forecasting.competition.data import full_data
    full = full_data()
    models = runnable() if step == "r3" else runnable_r3b()
    rows, infos = [], {}
    with ProcessPoolExecutor(workers) as ex:
        for T, r, info in ex.map(_one, [(T, window, models, step == "r3") for T in origins(full)]):
            rows += r
            infos[str(T)] = info
            if verbose:
                print(T, flush=True)
    df = pd.DataFrame(rows, columns=COLS).sort_values(["model", "target", "origin", "step"])
    df.to_csv(OUT / f"{step}_{window}.csv", index=False, float_format="%.17g")
    df = pd.read_csv(OUT / f"{step}_{window}.csv")           # check sums of the CSV as written
    sums = "".join(f'"{m}" = {float(df[df["model"] == m]["log_forecast"].sum())!r}\n'
                   for m in sorted(df["model"].unique()))
    fails = sum(not v["opt_success"] for i in infos.values() for v in i.values())
    (OUT / f"{step}_{window}.meta.toml").write_text(
        "[sum_log_forecast]\n" + sums + f"\n[optimiser]\nfailed = {fails}\n"
        + "\n[libraries]\n" + "".join(f'"{k}" = "{v}"\n' for k, v in library_versions().items()))
    import json
    (OUT / f"{step}_{window}.hyper.json").write_text(json.dumps(infos, indent=1, default=float))
    return df


# ----------------------------------------------------------------------------- scoring
def _checked(f) -> pd.DataFrame:
    bt = pd.read_csv(f)
    meta = tomllib.loads(f.with_suffix(".meta.toml").read_text())["sum_log_forecast"]
    for m, s in meta.items():
        got = float(bt[bt["model"] == m]["log_forecast"].sum())
        if not np.isclose(got, s, rtol=1e-10, atol=0):
            raise SystemExit(f"{f.name}: {m} check sum {got!r} != meta {s!r}")
    return bt


def scored(window: str, full, step: str = "r3") -> pd.DataFrame:
    """Scaled absolute errors of a step's backtest file; step b adds B1 and its incumbent
    B1-CPB from round three's file (settings_r3b.toml: not re-estimated)."""
    from forecasting.competition.backtest import _start
    from forecasting.models import mase_scale
    bt = _checked(OUT / f"{step}_{window}.csv")
    if step == "r3b":
        r3 = _checked(OUT / f"r3_{window}.csv")
        bt = pd.concat([bt, r3[r3["model"].isin(["B1", "B1-CPB"])]], ignore_index=True)
    bt["origin"] = pd.PeriodIndex(bt["origin"], freq="Q")
    bt["period"] = pd.PeriodIndex(bt["period"], freq="Q")
    out = []
    for tgt, col in TARGETS.items():
        lvl = np.exp(full.q[col].dropna())
        d = bt[bt["target"] == tgt].copy()
        d["outcome"] = d["period"].map(lambda p: lvl.get(p, np.nan))
        scales = {T: mase_scale(lvl.loc[_start(window, T):T]) for T in d["origin"].unique()}
        d["scale"] = d["origin"].map(scales)
        d["forecast"] = np.exp(d["log_forecast"])
        d["loss"] = (d["outcome"] - d["forecast"]).abs() / d["scale"]
        out.append(d)
    return pd.concat(out, ignore_index=True)


def report_r3(window: str, produced_by: str) -> dict:
    """Records comp.r3.<window>.*: mean MASE and ratio to B1 and to the benchmark (price
    targets) per model, target and horizon group; 80% coverage; provisional Holm-adjusted
    tests of every registered comparison (provisional until the registration is merged);
    live forecasts are not part of this round."""
    from datalayer import record
    from forecasting.competition.data import full_data
    from forecasting.competition.evaluate import FIT_RTOL, GROUPS, compare
    full = full_data()
    sc = scored(window, full)
    per = f"origins {sc['origin'].min()}-{sc['origin'].max()}"
    from forecasting.competition.report import INPUTS
    INPUTS = [*INPUTS, "WORLD_CPB_WTM_M"] if "WORLD_CPB_WTM_M" not in INPUTS else list(INPUTS)
    if any(m in S3["round3"]["variants_after_data"] for m in sc["model"].unique()):
        INPUTS.append("EA_EUROSTAT_EURUSD_M")
    res = {}

    def rec(key, val, transform, units, rtol=FIT_RTOL):
        rid = f"comp.r3.{window}.{key}"
        record(rid, float(val), series_id=INPUTS, units=units, transform=transform,
               period=per, produced_by=produced_by, kind="model", rtol=rtol)
        res[rid] = float(val)

    models = sorted(sc["model"].unique())
    for tgt in TARGETS:
        for g, steps in GROUPS.items():
            d = sc[(sc["target"] == tgt) & sc["step"].isin(steps) & sc["loss"].notna()]
            mase = d.groupby("model")["loss"].mean()
            for m in models:
                if m not in mase:
                    continue
                rec(f"{tgt}.{m}.{g}.mase", mase[m], "mean scaled absolute error over the group's steps and origins", "ratio")
                if m != "B1" and "B1" in mase:
                    rec(f"{tgt}.{m}.{g}.ratio_b1", mase[m] / mase["B1"], "MASE relative to B1", "ratio")
                if m != "BENCH" and "BENCH" in mase:
                    rec(f"{tgt}.{m}.{g}.ratio_bench", mase[m] / mase["BENCH"], "MASE relative to the benchmark", "ratio")
            iv = d[d["q90"] > d["q10"]]
            for m, dd in iv.groupby("model"):
                cov = ((dd["outcome"] >= np.exp(dd["q10"])) & (dd["outcome"] <= np.exp(dd["q90"]))).mean() * 100
                rec(f"{tgt}.{m}.{g}.cov80", cov, "share of outcomes inside the model's 80 % interval", "%")
    # terms of trade (settings_r3 [round3] reported_not_tested): export minus import price, in
    # logs, from each model's median price paths; mean absolute error in log points x 100
    xp = sc[sc["target"] == "FI_EXP_PRICE_SA"].set_index(["origin", "model", "step"])
    mp = sc[sc["target"] == "FI_IMP_PRICE_SA"].set_index(["origin", "model", "step"])
    j = xp.join(mp, lsuffix="_x", rsuffix="_m", how="inner").reset_index()
    j["tot_err"] = 100 * ((j["log_forecast_x"] - j["log_forecast_m"])
                          - (np.log(j["outcome_x"]) - np.log(j["outcome_m"]))).abs()
    for g, steps in GROUPS.items():
        tm = j[j["step"].isin(steps) & j["tot_err"].notna()].groupby("model")["tot_err"].mean()
        for m, v in tm.items():
            rec(f"tot.{m}.{g}.mae", v, "mean absolute error of log(export price) - log(import price), "
                "difference of the median price paths, x 100", "log points x 100")
    # diagnostics from the per-origin hyperparameters (forecasts/competition/r3_<window>.hyper.json)
    hyp = json.loads((OUT / f"r3_{window}.hyper.json").read_text())
    kap = [o["B1-PLR-D"]["kappa"] for o in hyp.values() if "B1-PLR-D" in o]
    if kap:
        rec("diag.B1-PLR-D.kappa_near_zero_pct", 100 * np.mean(np.array(kap) < 1e-3),
            "share of origins where the trend prior's kappa is below 0.001 (trend switched off)", "%", rtol=None)
    rag = [len(o["B1-RE"]["ragged"]) > 0 for o in hyp.values() if "B1-RE" in o]
    if rag:
        rec("diag.B1-RE.origins_with_ragged_edge", sum(rag),
            "origins where at least one month of the next quarter was published by the cut-off", "count", rtol=None)
    rec("diag.origins", len(hyp), "forecast origins in the window", "count", rtol=None)
    # provisional registered tests (the formal analysis files follow after the registration merges)
    alpha = tomllib.loads((ROOT / "forecasting" / "competition" / "settings.toml").read_text())["test"]["alpha"]
    # registered sample: settings.toml [backtest] last_origin, expanding window only
    s1 = tomllib.loads((ROOT / "forecasting" / "competition" / "settings.toml").read_text())["backtest"]
    sc = sc[(sc["origin"] >= pd.Period(s1["first_origin"], freq="Q"))
            & (sc["origin"] <= pd.Period(s1["last_origin"], freq="Q"))]
    present = set(sc["model"].unique())
    comps = [(v, "B1", S3["round3"]["targets"]) for v in [*S3["round3"]["variants"],
             *S3["round3"]["variants_after_data"]] if v in present] if window == "expanding" else []
    comps += [(a, b, t) for a, b, t in S3["round3"]["also"] if window == "expanding" and {a, b} <= present]
    nrej = 0
    for chal, inc, tgts in comps:
        ps = []
        for tgt in tgts:
            for g in GROUPS:
                r = compare(sc, chal, inc, tgt, g)
                key = f"test.{chal}_vs_{inc}.{tgt}.{g}"
                if not math.isnan(r["p_value"]):
                    rec(f"{key}.p", r["p_value"], "one-sided DM-HLN p-value (provisional)", "probability")
                ps.append((key, r["p_value"]))
        valid = sorted([(p, k) for k, p in ps if not math.isnan(p)])
        m_ = len(valid)
        running = 0.0
        for i, (p, k) in enumerate(valid):
            running = max(running, min(1.0, (m_ - i) * p))
            rec(f"{k}.holm", running, f"Holm-adjusted within the family of {m_} (provisional)", "probability")
            nrej += running < alpha
    if comps:
        rec("summary.provisional_rejections", nrej, "count of Holm-adjusted p below alpha", "count", rtol=None)
    for m in models:
        if m in ("B1", "BENCH"):
            continue
        k = sum(res.get(f"comp.r3.{window}.{t}.{m}.{g}.ratio_b1", np.inf) < 1 for t in TARGETS for g in GROUPS)
        rec(f"summary.{m}.better_than_b1_groups", k, "target and horizon groups with MASE below B1's", "count", rtol=None)
    return res


def report_r3b(window: str, produced_by: str) -> dict:
    """Records comp.r3b.<window>.*: each step-b variant's mean MASE and its ratio to the
    incumbent B1-CPB and to B1 per target and horizon group; the provisional Holm-adjusted
    registered tests (expanding window, registered origins) and summary counts."""
    from datalayer import record
    from forecasting.competition.data import full_data
    from forecasting.competition.evaluate import FIT_RTOL, GROUPS, compare
    from forecasting.competition.report import INPUTS
    r = tomllib.loads((ROOT / "forecasting" / "competition" / "settings_r3b.toml").read_text())["round3b"]
    inc = r["incumbent"]
    full = full_data()
    sc = scored(window, full, "r3b")
    per = f"origins {sc['origin'].min()}-{sc['origin'].max()}"
    variants = [m for m in [*r["variants"], *r["variants_after_data"]] if m in set(sc["model"])]
    sids = [*INPUTS, "WORLD_CPB_WTM_M"] + (["EA_EUROSTAT_EURUSD_M"] if "B1-CPB-EXT" in variants else [])
    res = {}

    def rec(key, val, transform, units, rtol=FIT_RTOL):
        rid = f"comp.r3b.{window}.{key}"
        record(rid, float(val), series_id=sids, units=units, transform=transform,
               period=per, produced_by=produced_by, kind="model", rtol=rtol)
        res[rid] = float(val)

    for tgt in TARGETS:
        for g, steps in GROUPS.items():
            d = sc[(sc["target"] == tgt) & sc["step"].isin(steps) & sc["loss"].notna()]
            mase = d.groupby("model")["loss"].mean()
            for m in variants:
                rec(f"{tgt}.{m}.{g}.mase", mase[m], "mean scaled absolute error over the group's steps and origins", "ratio")
                rec(f"{tgt}.{m}.{g}.ratio_inc", mase[m] / mase[inc], f"MASE relative to {inc}", "ratio")
                rec(f"{tgt}.{m}.{g}.ratio_b1", mase[m] / mase["B1"], "MASE relative to B1", "ratio")
    for m in variants:
        k = sum(res[f"comp.r3b.{window}.{t}.{m}.{g}.ratio_inc"] < 1 for t in TARGETS for g in GROUPS)
        rec(f"summary.{m}.better_than_inc_groups", k, f"target and horizon groups with MASE below {inc}'s", "count", rtol=None)
        k = sum(res[f"comp.r3b.{window}.{t}.{m}.{g}.ratio_b1"] < 1 for t in TARGETS for g in GROUPS)
        rec(f"summary.{m}.better_than_b1_groups", k, "target and horizon groups with MASE below B1's", "count", rtol=None)
    if window != "expanding":
        return res
    s1 = tomllib.loads((ROOT / "forecasting" / "competition" / "settings.toml").read_text())
    alpha = s1["test"]["alpha"]
    sc = sc[(sc["origin"] >= pd.Period(s1["backtest"]["first_origin"], freq="Q"))
            & (sc["origin"] <= pd.Period(s1["backtest"]["last_origin"], freq="Q"))]
    nrej = 0
    for chal in variants:
        ps = []
        for tgt in TARGETS:
            for g in GROUPS:
                p = compare(sc, chal, inc, tgt, g)["p_value"]
                key = f"test.{chal}_vs_{inc}.{tgt}.{g}"
                if not math.isnan(p):
                    rec(f"{key}.p", p, "one-sided DM-HLN p-value (provisional)", "probability")
                ps.append((key, p))
        valid = sorted([(p, k) for k, p in ps if not math.isnan(p)])
        running = 0.0
        for i, (p, k) in enumerate(valid):
            running = max(running, min(1.0, (len(valid) - i) * p))
            rec(f"{k}.holm", running, f"Holm-adjusted within the family of {len(valid)} (provisional)", "probability")
            nrej += running < alpha
    rec("summary.provisional_rejections", nrej, "count of Holm-adjusted p below alpha", "count", rtol=None)
    return res
