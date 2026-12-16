"""Round six, model A1: equal-weight pool of bridge equations (settings_r6.toml
[models.A1]; design docs/design/trade-models-v2.md section A1).

For each target and each set S of one or two indicators of its pool:
    dy_t = b0 + a dy_{t-1} + sum_{i in S} (b_i0 dx_i,t + b_i1 dx_i,t-1) + e_t,
quarterly log growth, OLS on the window's quarters with complete data. Monthly indicator
months not yet published are filled by an auxiliary monthly BVAR on the pool (NIW,
Minnesota + sum-of-coefficients + single-unit-root dummies, lambda, mu, delta by maximum
marginal likelihood as B1, no pandemic scaling), conditioned month by month on the months
that are published for some indicators (sequential Gaussian conditioning: filtering, not
smoothing). Steps beyond one iterate the equation with the forecast dy and the auxiliary
paths. Point = mean of the equations' median paths; density = equal-weight mixture of all
equations' paths (auxiliary draw + normal residual draws).
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd
from scipy import optimize
from scipy.stats import invwishart

from forecasting.competition import models as M
from forecasting.competition.data import _quarterly_mean, at_origin, cutoff, stl_sa

POOLS = {
    "FI_EXP_VOL_SA": ("x_vol", ["cvx", "world_trade", "ea_imports", "ip_fin", "ip_deu", "ip_swe", "ip_usa"]),
    "FI_IMP_VOL_SA": ("m_vol", ["cvm", "world_trade", "ea_imports", "ip_fin", "ip_deu", "ip_swe", "ip_usa"]),
    "FI_EXP_PRICE_SA": ("x_p", ["price_x", "price_m", "reer"]),
    "FI_IMP_PRICE_SA": ("m_p", ["price_x", "price_m", "reer"]),
}
AUX_LAGS = 6
AUX_DRAWS = 200
SEED = 20261216
START = pd.Period("2000Q1", freq="Q")


def monthly_pool(full, T: pd.Period, start: pd.Period, names: list[str]) -> pd.DataFrame:
    """Monthly log indicators published by T's cut-off, from the window start. Customs
    values are seasonally adjusted by STL on the window's months (as data.py) and deflated
    by the price index; the deflated series ends at the earlier of the two edges."""
    c = cutoff(T) - 1
    m0 = start.asfreq("M", "start")

    def pub(col):
        s = full.m[col]
        s = s[(s.index <= c - full.lags[col]) & (s.index >= m0)].dropna()
        return s

    out = {}
    for nm in names:
        if nm in ("cvx", "cvm"):
            cust, pr = ("cust_x", "price_x") if nm == "cvx" else ("cust_m", "price_m")
            a, b = stl_sa(pub(cust)), pub(pr)
            out[nm] = (a - b).dropna()
        else:
            out[nm] = pub(nm)
    return pd.DataFrame(out)


def gauss_conditional(mean: np.ndarray, S: np.ndarray, o: np.ndarray, x: np.ndarray):
    """Mean and covariance of the unobserved block of N(mean, S) given the observed block
    (mask o) equal to x[o]."""
    u = ~o
    Soo, Suo = S[np.ix_(o, o)], S[np.ix_(u, o)]
    K = Suo @ np.linalg.inv(Soo)
    return mean[u] + K @ (x[o] - mean[o]), S[np.ix_(u, u)] - K @ Suo.T


def _aux_bvar(P: pd.DataFrame, end: pd.Period, rng) -> tuple[np.ndarray, pd.PeriodIndex, dict]:
    """Paths (AUX_DRAWS x months x k) of the pool from the first month after the balanced
    panel to `end`, conditioned on published months."""
    bal = P.dropna()
    if len(bal) != (bal.index.max() - bal.index.min()).n + 1:   # review baf29850 F4
        raise ValueError("A1: an indicator has an interior missing month")
    Zv = bal.to_numpy()
    n, p = Zv.shape[1], AUX_LAGS
    Y, X = M._lag(Zv, p)
    sig = np.array([np.std(np.diff(Zv[:, i]) - np.diff(Zv[:, i]).mean(), ddof=1) for i in range(n)])
    ones = np.ones(len(Y))

    def nll(v):
        lam, mu, dl = np.exp(v)
        Yd, Xd = M._dummies(Zv, sig, p, lam, mu, dl)
        try:
            return -M._logml(Y, X, Yd, Xd, ones)[0]
        except np.linalg.LinAlgError:
            return 1e10

    bounds = [(np.log(1e-3), np.log(10))] * 3
    res = optimize.minimize(nll, [np.log(0.2), 0.0, 0.0], method="L-BFGS-B", bounds=bounds,
                            options={"ftol": 1e-13, "gtol": 1e-7, "eps": 1e-6, "maxiter": 2000})
    if not res.success:
        alt = optimize.minimize(nll, res.x, method="Powell", bounds=bounds,
                                options={"xtol": 1e-6, "ftol": 1e-10, "maxfev": 20000})
        if alt.fun < res.fun:
            res = alt
    lam, mu, dl = np.exp(res.x)
    Yd, Xd = M._dummies(Zv, sig, p, lam, mu, dl)
    _, XtX, B, S, nu = M._logml(Y, X, Yd, Xd, ones)
    Sig = invwishart.rvs(df=nu, scale=S, size=AUX_DRAWS, random_state=rng)
    XtXi = np.linalg.inv(XtX)
    Lx = np.linalg.cholesky((XtXi + XtXi.T) / 2)
    months = pd.period_range(bal.index.max() + 1, end, freq="M")
    obs = P.reindex(months).to_numpy()
    k = X.shape[1]
    out = np.empty((AUX_DRAWS, len(months), n))
    for d in range(AUX_DRAWS):
        Sd = Sig[d]
        Bd = B + Lx @ rng.standard_normal((k, n)) @ np.linalg.cholesky(Sd).T
        hist = list(Zv[-p:])
        for h in range(len(months)):
            x = np.concatenate([hist[-l - 1] for l in range(p)] + [[1.0]])
            mean = x @ Bd
            o = ~np.isnan(obs[h])
            z = np.empty(n)
            if o.all():
                z = obs[h].copy()
            elif not o.any():
                z = mean + np.linalg.cholesky(Sd) @ rng.standard_normal(n)
            else:                                        # Gaussian conditional on published months
                cm, cv = gauss_conditional(mean, Sd, o, obs[h])
                z[o] = obs[h][o]
                z[~o] = cm + np.linalg.cholesky((cv + cv.T) / 2) @ rng.standard_normal((~o).sum())
            hist.append(z)
            out[d, h] = z
    return out, months, {"lambda": float(lam), "mu": float(mu), "delta": float(dl), "opt_success": bool(res.success)}


def _quarterly_paths(P: pd.DataFrame, aux: np.ndarray, months, T: pd.Period) -> tuple[pd.DataFrame, np.ndarray, pd.PeriodIndex]:
    """Quarterly means of the indicators: actual complete quarters (DataFrame) and, per aux
    draw, quarters from the first not fully published one to T + H (draws x quarters x k)."""
    qa = pd.DataFrame({c: _quarterly_mean(P[c]) for c in P.columns}).dropna()
    if len(qa) != (qa.index.max() - qa.index.min()).n + 1:   # review F8: growth needs contiguous quarters
        raise ValueError("A1: an indicator has an interior quarter with missing months")
    full_months = pd.period_range(P.index.min(), months.max(), freq="M")
    q_first = qa.index.max() + 1
    qs = pd.period_range(q_first, T + M.H, freq="Q")
    base = P.reindex(full_months).to_numpy()
    out = np.empty((aux.shape[0], len(qs), P.shape[1]))
    pos = {m: i for i, m in enumerate(months)}
    for d in range(aux.shape[0]):
        Zd = base.copy()
        for m, i in pos.items():
            Zd[full_months.get_loc(m)] = aux[d, i]
        for j, qq in enumerate(qs):
            idx = [full_months.get_loc(m) for m in pd.period_range(qq.asfreq("M", "start"), qq.asfreq("M", "end"), freq="M")]
            out[d, j] = Zd[idx].mean(axis=0)
    return qa, out, qs


def a1_origin(full, T: pd.Period, window: str):
    """Pooled paths per target: dict target -> (paths (n_eq * AUX_DRAWS) x H of log levels,
    per-equation median paths), and diagnostics."""
    from forecasting.competition.backtest import _start
    s = _start(window, T)
    start = START if s is None or s < START else s
    o = at_origin(full, T, start)
    rng = np.random.default_rng(SEED + T.ordinal + (0 if window == "expanding" else 7919))
    out, info = {}, {}
    cache = {}
    for tgt, (var, pool) in POOLS.items():
        key = tuple(pool)
        if key not in cache:
            P = monthly_pool(full, T, start, pool)
            first = max(P[c].first_valid_index() for c in P.columns)
            P = P.loc[first:]
            aux, months, hyp = _aux_bvar(P, (T + M.H).asfreq("M", "end"), rng)
            qa, qp, qs = _quarterly_paths(P, aux, months, T)
            lv = np.concatenate([np.repeat(qa.to_numpy()[None], qp.shape[0], 0), qp], axis=1)
            G = np.diff(lv, axis=1)                          # growth, quarters qa[1:] + qs
            gq = list(qa.index[1:]) + list(qs)
            cache[key] = (P, qa, qp, qs, hyp, (G, gq))
        P, qa, qp, qs, hyp, _ = cache[key]
        y = o.q[var].loc[:T].dropna()
        dy = y.diff()
        dqa = qa.diff()
        names = list(P.columns)
        sets = [(i,) for i in range(len(names))] + list(itertools.combinations(range(len(names)), 2))
        eq_paths, eq_med = [], []
        for S_ in sets:
            cols = {}
            for i in S_:
                cols[f"x{i}"] = dqa.iloc[:, i]
                cols[f"x{i}l"] = dqa.iloc[:, i].shift(1)
            D = pd.DataFrame({"dy": dy, "dyl": dy.shift(1), **cols}).dropna()
            D = D.loc[:T]
            Xm = np.column_stack([np.ones(len(D)), D.drop(columns="dy").to_numpy()])
            beta, *_ = np.linalg.lstsq(Xm, D["dy"].to_numpy(), rcond=None)
            resid = D["dy"].to_numpy() - Xm @ beta
            sd = np.sqrt(resid @ resid / (len(resid) - Xm.shape[1]))
            # indicator growth per quarter and draw: actual where complete, aux draws after
            G, gq = cache[key][-1]
            cols_ = list(S_)
            pos = {q: i for i, q in enumerate(gq)}
            nd = G.shape[0]
            paths = np.empty((nd, M.H))
            dprev = np.full(nd, dy.loc[T])
            yl = np.full(nd, y.loc[T])
            for h in range(1, M.H + 1):
                q = T + h
                Xh = [np.ones(nd), dprev]
                for i in cols_:
                    Xh += [G[:, pos[q], i], G[:, pos[q - 1], i]]
                dyh = np.column_stack(Xh) @ beta + sd * rng.standard_normal(nd)
                yl = yl + dyh
                paths[:, h - 1] = yl
                dprev = dyh
            eq_paths.append(paths)
            eq_med.append(np.median(paths, axis=0))
        allp = np.vstack(eq_paths)
        out[tgt] = (allp, np.mean(eq_med, axis=0))
        info[tgt] = {"equations": len(sets), "aux": hyp, "first_quarter": str(qa.index.min())}
    return out, info
