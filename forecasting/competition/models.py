"""Round-1 models of the competition (design v5, settings.toml). Every function takes an
`Origin` (data published by the origin's cut-off, see data.py) and returns log-level
point forecasts for steps 1..H after the origin quarter T.

Built in round 1: benchmark (BENCH), B1 BVAR, B2 error-correction equations, B3
threshold error correction, C3 (B2 plus boosting on B2's known errors, in backtest.py),
D1 PCA-OLS, D2 ridge, D3 lasso. Not yet built: A1, A2, A3, C1, C2 and the B1 variants.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from scipy import optimize
from scipy.special import multigammaln
from scipy.linalg import solve_triangular

from forecasting.models import forecast as uni_forecast

H = 13
TARGETS = {"FI_EXP_VOL_SA": "x_vol", "FI_EXP_VAL_SA": "x_val",
           "FI_IMP_VOL_SA": "m_vol", "FI_IMP_VAL_SA": "m_val"}
INDICATORS = ["cust_x", "cust_m", "price_x", "price_m", "world_trade", "ea_imports",
              "ip_fin", "ip_deu", "ip_swe", "ip_usa", "ip_nld", "ip_chn", "ip_nor",
              "ip_pol", "ip_gbr", "reer"]
B1_VARS = ["x_vol", "m_vol", "x_p", "m_p", "fdem", "q_comp", "ip_fin", "world_trade"]
PANDEMIC = pd.Period("2020Q1", freq="Q")
DRIVER_THIN = 10            # every 10th of the B1 draws drives B2/B3/C3 (200 paths)
IMPORT_DRIVER_VARS = ["d_imp", "rel_pm"]
IMPORT_DRIVERS = "b1"       # Tatu 2026-12-11: import drivers from B1 (10-variable BVAR)
SEED = 20261211
DRAWS = 2000
def _settings() -> dict:
    import tomllib
    from pathlib import Path
    return tomllib.loads((Path(__file__).with_name("settings.toml")).read_text())


_S = _settings()
MIN_C3 = int(_S["models"]["C3"]["min_training_errors"])
VALIDATION = int(_S["leakage"]["validation_quarters"])


# ----------------------------------------------------------------------------- helpers
def fill_edge(q: pd.DataFrame, cols: list[str], T: pd.Period) -> pd.DataFrame:
    """Extend indicator columns with missing quarters at the end (up to T) by an AR(1)
    on their quarterly differences, fitted on the column's own history in the window."""
    q = q.copy()
    for c in cols:
        s = q[c].loc[:T]
        last = s.last_valid_index()
        if last is None or last >= T:
            continue
        d = s.loc[:last].diff().dropna()
        if len(d) < 6:
            continue
        x, y = d.to_numpy()[:-1], d.to_numpy()[1:]
        A = np.column_stack([np.ones_like(x), x])
        a, b = np.linalg.lstsq(A, y, rcond=None)[0]
        lvl, dd = s.loc[last], d.iloc[-1]
        p = last + 1
        while p <= T:
            dd = a + b * dd
            lvl = lvl + dd
            q.loc[p, c] = lvl
            p += 1
    return q


def ar1_path(s: pd.Series, h: int) -> np.ndarray:
    """Level path from an AR(1) on differences (drivers B1 does not cover)."""
    d = s.dropna().diff().dropna().to_numpy()
    A = np.column_stack([np.ones(len(d) - 1), d[:-1]])
    a, b = np.linalg.lstsq(A, d[1:], rcond=None)[0]
    out, lvl, dd = [], s.dropna().iloc[-1], d[-1]
    for _ in range(h):
        dd = a + b * dd
        lvl += dd
        out.append(lvl)
    return np.array(out)


# ----------------------------------------------------------------------------- benchmark
def bench(o, target: str, start: pd.Period | None = None) -> np.ndarray:
    col = TARGETS[target]
    y = np.exp(o.q[col].loc[:o.T].dropna())
    if start is not None:
        y = y.loc[start:]
    periods = pd.period_range(o.T + 1, periods=H, freq="Q")
    f = uni_forecast(y, periods, ("ar", "arima", "ets", "ensemble"))["ensemble"]
    return np.log(f["point"].to_numpy())


# ----------------------------------------------------------------------------- B1 BVAR
def _dummies(Y0: np.ndarray, sig: np.ndarray, p: int, lam: float, mu: float, dl: float):
    n = Y0.shape[1]
    k = n * p + 1
    ybar = Y0[:p].mean(axis=0)
    Yd, Xd = [], []
    # Minnesota: own first lag centred on one (random walk in levels)
    y = np.zeros((n * p, n)); x = np.zeros((n * p, k))
    y[:n] = np.diag(sig) / lam
    for l in range(p):
        x[l * n:(l + 1) * n, l * n:(l + 1) * n] = np.diag(sig) * (l + 1) / lam
    Yd.append(y); Xd.append(x)
    Yd.append(np.diag(sig)); Xd.append(np.zeros((n, k)))                 # covariance
    y = np.zeros((1, n)); x = np.zeros((1, k)); x[0, -1] = 1e-4          # (near) flat constant
    Yd.append(y); Xd.append(x)
    Yd.append(np.diag(ybar) / mu)                                        # sum of coefficients
    x = np.zeros((n, k))
    for l in range(p):
        x[:, l * n:(l + 1) * n] = np.diag(ybar) / mu
    Xd.append(x)
    x = np.zeros((1, k)); x[0, :n * p] = np.tile(ybar, p) / dl; x[0, -1] = 1 / dl
    Yd.append(ybar[None, :] / dl); Xd.append(x)                          # single unit root
    return np.vstack(Yd), np.vstack(Xd)


def _lag(Z: np.ndarray, p: int):
    T = Z.shape[0]
    X = np.hstack([Z[p - l - 1:T - l - 1] for l in range(p)] + [np.ones((T - p, 1))])
    return Z[p:], X


def _scale(idx, theta):
    """Lenza-Primiceri pandemic scaling s_t for the quarters in idx."""
    s0, s1, s2, rho = theta
    out = np.ones(len(idx))
    for i, t in enumerate(idx):
        j = (t - PANDEMIC).n
        if j == 0: out[i] = s0
        elif j == 1: out[i] = s1
        elif j == 2: out[i] = s2
        elif j > 2: out[i] = 1 + (s2 - 1) * rho ** (j - 2)
    return out


def _logml(Y, X, Yd, Xd, s):
    n = Y.shape[1]; k = X.shape[1]; T = Y.shape[0]; Td = Yd.shape[0]
    Y = Y / s[:, None]; X = X / s[:, None]
    nu0 = Td - k

    def post(Ya, Xa):
        # QR instead of normal equations (review: the objective was noisy at ~1e-7,
        # enough to derail finite-difference gradients); log|X'X| = 2 sum log|diag R|
        Qm, R = np.linalg.qr(Xa)
        B = solve_triangular(R, Qm.T @ Ya)
        E = Ya - Xa @ B
        return R.T @ R, B, E.T @ E, 2 * np.log(np.abs(np.diag(R))).sum()

    _, _, Sd, ldXd = post(Yd, Xd)
    XtX, B, S, ldX = post(np.vstack([Yd, Y]), np.vstack([Xd, X]))
    ld = lambda A: np.linalg.slogdet(A)[1]
    ll = (-n * T / 2 * np.log(np.pi) + multigammaln((T + nu0) / 2, n) - multigammaln(nu0 / 2, n)
          - n / 2 * (ldX - ldXd) - (T + nu0) / 2 * ld(S) + nu0 / 2 * ld(Sd)
          - n * np.log(s).sum())
    return ll, XtX, B, S, T + nu0


# Largest gap (log points of marginal likelihood) allowed between a fresh optimum and a stored
# one: twice the largest gap seen between processors. It checks that the stored point is an
# optimum, not that a fresh fit finds the same hyperparameters (the optimum is flat).
FIT_TOL = 1e-3


def b1(o, p: int = 4, start: pd.Period | None = None, draws: int = DRAWS,
       stored: dict | None = None) -> pd.DataFrame:
    """Posterior-median log-level paths of all B1 variables, steps 1..H; the thinned
    posterior draws are in .attrs["paths"] (draws x H x variables).

    The optimum is flat in some directions, so its location depends on the processor (numpy's
    AVX-512 code rounds differently). `stored` = {"v", "nll", "opt_success"} from an earlier fit
    fixes the hyperparameters. The fit still runs: b1 raises if the stored point has another
    objective value on this data, or if the fresh optimum differs from it by more than FIT_TOL."""
    vars_ = B1_VARS + (IMPORT_DRIVER_VARS if IMPORT_DRIVERS == "b1" else [])
    q = o.q.loc[start:] if start is not None else o.q
    q = fill_edge(q, ["fdem", "ip_fin", "world_trade", "q_comp", "d_imp", "rel_pm"], o.T)
    Z = q[vars_].loc[:o.T]
    Z = _contiguous_to_T(Z.dropna(), o.T, "B1")
    Zv = Z.to_numpy()
    Y, X = _lag(Zv, p)
    idx = Z.index[p:]
    n = Zv.shape[1]
    sig = np.array([np.std(np.diff(Zv[:, i]) - np.diff(Zv[:, i]).mean(), ddof=1) for i in range(n)])
    pand = idx.max() >= PANDEMIC + 2 and idx.min() < PANDEMIC

    def unpack(v):
        lam, mu, dl = np.exp(v[:3])
        theta = (np.exp(v[3]), np.exp(v[4]), np.exp(v[5]), 1 / (1 + np.exp(-v[6]))) if pand else (1, 1, 1, 0)
        return lam, mu, dl, theta

    def nll(v):
        lam, mu, dl, theta = unpack(v)
        Yd, Xd = _dummies(Zv, sig, p, lam, mu, dl)
        try:
            return -_logml(Y, X, Yd, Xd, _scale(idx, theta))[0]
        except np.linalg.LinAlgError:
            return 1e10

    v0 = [np.log(0.2), np.log(1.0), np.log(1.0)] + ([np.log(3), np.log(2), np.log(1.5), 0.0] if pand else [])
    bounds = [(np.log(1e-3), np.log(10))] * 3 + ([(0, np.log(50))] * 3 + [(-5, 5)] if pand else [])
    # finite-difference step well above the objective's float noise (~1e-11 with QR)
    lbfgs = {"ftol": 1e-13, "gtol": 1e-7, "eps": 1e-6, "maxiter": 2000}
    res = optimize.minimize(nll, v0, method="L-BFGS-B", bounds=bounds, options=lbfgs)
    if not res.success:   # line search failed: polish with a derivative-free search, keep the better
        alt = optimize.minimize(nll, res.x, method="Powell", bounds=bounds,
                                options={"xtol": 1e-6, "ftol": 1e-10, "maxfev": 20000})
        if alt.fun < res.fun:
            res = alt
    fit = {"v": [float(a) for a in res.x], "nll": float(res.fun), "opt_success": bool(res.success)}
    if stored is not None:
        now = float(nll(np.array(stored["v"]))) if len(stored["v"]) == len(v0) else np.nan
        if not abs(now - stored["nll"]) < 1e-6:
            raise ValueError(f"B1 at {o.T}: stored fit does not belong to this data "
                             f"(objective {now}, stored {stored['nll']})")
        if abs(fit["nll"] - stored["nll"]) > FIT_TOL:
            raise ValueError(f"B1 at {o.T}: fresh optimum {fit['nll']} and stored fit "
                             f"{stored['nll']} differ by more than {FIT_TOL}")
        fit = stored
    lam, mu, dl, theta = unpack(np.array(fit["v"]))
    Yd, Xd = _dummies(Zv, sig, p, lam, mu, dl)
    s = _scale(idx, theta)
    _, XtX, B, S, nu = _logml(Y, X, Yd, Xd, s)

    rng = np.random.default_rng(SEED)
    from scipy.stats import invwishart
    Sig = invwishart.rvs(df=nu, scale=S, size=draws, random_state=rng)
    XtXi = np.linalg.inv(XtX)
    Lx = np.linalg.cholesky((XtXi + XtXi.T) / 2)
    fut_s = _scale(pd.period_range(o.T + 1, periods=H, freq="Q"), theta)
    k = X.shape[1]
    paths = np.empty((draws, H, n))
    for d in range(draws):
        Ls = np.linalg.cholesky(Sig[d])
        Bd = B + Lx @ rng.standard_normal((k, n)) @ Ls.T
        hist = list(Zv[-p:])
        for h in range(H):
            x = np.concatenate([hist[-l - 1] for l in range(p)] + [[1.0]])
            z = x @ Bd + fut_s[h] * (Ls @ rng.standard_normal(n))
            hist.append(z)
            paths[d, h] = z
    med = np.median(paths, axis=0)
    out = pd.DataFrame(med, columns=vars_, index=pd.period_range(o.T + 1, periods=H, freq="Q"))
    out.attrs["paths"] = paths[::DRIVER_THIN]     # posterior draws for the ECM drivers
    out.attrs["vars"] = list(vars_)
    out["x_val"] = np.median(paths[:, :, 0] + paths[:, :, 2], axis=0)
    out["m_val"] = np.median(paths[:, :, 1] + paths[:, :, 3], axis=0)
    out.attrs["hyper"] = {"lambda": lam, "mu": mu, "delta": dl, "theta": theta}
    out.attrs["fit"] = fit
    out.attrs["opt_success"] = fit["opt_success"]   # review round 14, F3: counted by the backtest
    return out


# ----------------------------------------------------------------------------- B2 / B3
SPEC = {"x": ("x_vol", "fdem", "q_comp"), "m": ("m_vol", "d_imp", "rel_pm")}


def _ecm_frame(q: pd.DataFrame, side: str) -> pd.DataFrame:
    y, a, b = SPEC[side]
    f = pd.DataFrame({"dy": q[y].diff(), "y1": q[y].shift(1), "a1": q[a].shift(1),
                      "b1": q[b].shift(1), "dy1": q[y].diff().shift(1),
                      "da0": q[a].diff(), "da1": q[a].diff().shift(1),
                      "db0": q[b].diff(), "db1": q[b].diff().shift(1)})
    return f


SR = ["dy1", "da0", "da1", "db0", "db1"]


def _driver_paths(q, side, b1path) -> list[tuple[np.ndarray, np.ndarray]]:
    """Future driver paths: one pair per B1 posterior draw (exports; imports too when
    IMPORT_DRIVERS == "b1"), otherwise a single AR(1) path pair."""
    _, a, b = SPEC[side]
    names = b1path.attrs.get("vars", [])
    if a in names and b in names:
        P = b1path.attrs["paths"]
        ia, ib = names.index(a), names.index(b)
        return [(P[d, :, ia], P[d, :, ib]) for d in range(P.shape[0])]
    return [(ar1_path(q[a], H), ar1_path(q[b], H))]


def _iterate(q, side, coef_fn, fa, fb):
    y, a, b = SPEC[side]
    ys, as_, bs = list(q[y].to_numpy()), list(q[a].to_numpy()), list(q[b].to_numpy())
    out = []
    for h in range(H):
        as_.append(fa[h]); bs.append(fb[h])
        row = {"y1": ys[-1], "a1": as_[-2], "b1": bs[-2], "dy1": ys[-1] - ys[-2],
               "da0": as_[-1] - as_[-2], "da1": as_[-2] - as_[-3],
               "db0": bs[-1] - bs[-2], "db1": bs[-2] - bs[-3], "s": as_[-2] - as_[-6]}
        ys.append(ys[-1] + coef_fn(row))
        out.append(ys[-1])
    return np.array(out)


def _median_path(q, side, coef_fn, b1path):
    """Iterate the equation along every driver path; the forecast is the median."""
    return np.median([_iterate(q, side, coef_fn, fa, fb)
                      for fa, fb in _driver_paths(q, side, b1path)], axis=0)


def _prep(o, side, start):
    q = o.q.loc[start:] if start is not None else o.q
    q = fill_edge(q, ["fdem", "q_comp", "d_imp", "rel_pm"], o.T).loc[:o.T]
    y, a, b = SPEC[side]
    q = _contiguous_to_T(q[[y, a, b]].dropna(), o.T, f"ECM {side}")
    return q


def _contiguous_to_T(z: pd.DataFrame, T, who: str) -> pd.DataFrame:
    """Rows must end at the origin T (paths are labelled T+1..T+H) and have no interior
    gaps (lags and direct targets are positional). Review round 2, F5/F6."""
    if len(z) == 0 or z.index[-1] != T:
        raise ValueError(f"{who}: last complete row is {z.index[-1] if len(z) else None}, not origin {T}")
    if len(z) != (z.index[-1] - z.index[0]).n + 1:
        raise ValueError(f"{who}: interior missing quarters in the estimation sample")
    return z


def b2(o, side: str, b1path: pd.DataFrame, start=None, return_fit=False):
    q = _prep(o, side, start)
    f = _ecm_frame(q, side).dropna()
    cols = ["y1", "a1", "b1"] + SR
    Xm = np.column_stack([np.ones(len(f))] + [f[c] for c in cols])
    beta = np.linalg.lstsq(Xm, f["dy"].to_numpy(), rcond=None)[0]

    if return_fit:
        return None, beta, cols

    def coef(row):
        return beta[0] + sum(beta[i + 1] * row[c] for i, c in enumerate(cols))
    return _median_path(q, side, coef, b1path)


def b3(o, side: str, b1path: pd.DataFrame, start=None, min_share=0.15, return_fit=False):
    """Threshold ECM; returns (path, used_threshold: bool), or with return_fit the
    estimated (threshold, low-regime coefficients, high-regime coefficients) on
    [1, ec, dy1, da0, da1, db0, db1], None if it falls back to B2."""
    q = _prep(o, side, start)
    _, a, _ = SPEC[side]
    f = _ecm_frame(q, side)
    f["s"] = q[a].shift(1) - q[a].shift(5)
    f = f.dropna()
    _, beta, cols = b2(o, side, b1path, start, return_fit=True)
    gam = beta[1]
    lr = -beta[2:4] / gam
    f["ec"] = f["y1"] - lr[0] * f["a1"] - lr[1] * f["b1"]
    reg = ["ec"] + SR
    Xr = np.column_stack([np.ones(len(f))] + [f[c] for c in reg])
    k = Xr.shape[1]
    y = f["dy"].to_numpy(); s = f["s"].to_numpy()
    best = None
    for tau in np.unique(s):
        lo = s <= tau
        nlo, nhi = lo.sum(), (~lo).sum()
        if min(nlo, nhi) < max(min_share * len(s), k + 1):
            continue
        ssr, coefs = 0.0, []
        for mask in (lo, ~lo):
            c = np.linalg.lstsq(Xr[mask], y[mask], rcond=None)[0]
            ssr += ((y[mask] - Xr[mask] @ c) ** 2).sum()
            coefs.append(c)
        if best is None or ssr < best[0]:
            best = (ssr, tau, coefs)
    if best is None:
        return None if return_fit else (b2(o, side, b1path, start), False)
    _, tau, (clo, chi) = best
    if return_fit:
        return tau, clo, chi

    def coef(row):
        c = clo if row["s"] <= tau else chi
        ec = row["y1"] - lr[0] * row["a1"] - lr[1] * row["b1"]
        x = [1.0, ec] + [row[r] for r in SR]
        return float(np.dot(c, x))
    return _median_path(q, side, coef, b1path), True


def ecm_target(path_vol: np.ndarray, target: str, b1path: pd.DataFrame) -> np.ndarray:
    """Volume path to the requested target; value = volume + B1's price path."""
    if target.endswith("VOL_SA"):
        return path_vol
    price = "x_p" if target.startswith("FI_EXP") else "m_p"
    return path_vol + b1path[price].to_numpy()


# ----------------------------------------------------------------------------- D1-D3
def _panel(o, start):
    q = o.q.loc[start:] if start is not None else o.q
    q = fill_edge(q, INDICATORS, o.T).loc[:o.T]
    return q


def dlin(o, target: str, kind: str, start=None) -> np.ndarray:
    from sklearn.decomposition import PCA
    from sklearn.linear_model import Lasso, LinearRegression, Ridge

    col = TARGETS[target]
    q = _panel(o, start)
    X = q[INDICATORS].diff()
    X["dy"] = q[col].diff()
    X = X.dropna()
    y = q[col].reindex(X.index)
    if o.T not in X.index:
        raise ValueError(f"D model: no indicator row for the origin {o.T}")
    xT = X.loc[[o.T]].to_numpy()
    out = []
    grid = np.logspace(-3, 3, 13) if kind != "D1" else range(1, 7)
    for h in range(1, H + 1):
        # calendar shift on the full quarterly panel, then onto rows with indicators (F6)
        tgt = (q[col].shift(-h) - q[col]).reindex(X.index).dropna()
        Xh = X.loc[tgt.index].to_numpy(); yh = tgt.to_numpy()
        n = len(yh)

        def fit(Xa, ya, g):
            mu, sd = Xa.mean(0), Xa.std(0, ddof=0)
            sd[sd == 0] = 1
            Za = (Xa - mu) / sd
            if kind == "D1":
                r = min(g, Za.shape[1], len(Za) - 2)
                pca = PCA(n_components=r).fit(Za[:, :-1])          # indicators only
                lr = LinearRegression().fit(np.column_stack([pca.transform(Za[:, :-1]), Za[:, -1]]), ya)
                return lambda Xb: lr.predict(np.column_stack([pca.transform(((Xb - mu) / sd)[:, :-1]),
                                                              ((Xb - mu) / sd)[:, -1]]))
            m = (Ridge(alpha=g) if kind == "D2" else Lasso(alpha=g, max_iter=20000)).fit(Za, ya)
            return lambda Xb: m.predict((Xb - mu) / sd)

        with warnings.catch_warnings():
            warnings.simplefilter("always")      # passed on to the caller's count, not hidden
            if n - VALIDATION >= 8:
                errs = []
                for g in grid:
                    pr = fit(Xh[:n - VALIDATION], yh[:n - VALIDATION], g)(Xh[n - VALIDATION:])
                    errs.append(np.abs(pr - yh[n - VALIDATION:]).mean())
                g = list(grid)[int(np.argmin(errs))]
            else:
                g = list(grid)[len(grid) // 2] if kind != "D1" else 1
            pred = fit(Xh, yh, g)(xT)[0]
        out.append(q[col].loc[o.T] + pred)
    return np.array(out)


# ----------------------------------------------------------------------------- C3
C3_DECIMALS = 6


def c3_correction(feats_train: np.ndarray, err_train: np.ndarray, feats_now: np.ndarray,
                  origin_train: np.ndarray) -> np.ndarray:
    """Gradient boosting on B2's known errors (settings: depth 1-2, learning rate 0.05,
    at most 300 rounds, early stopping after 20 rounds without gain). Depth and the
    number of rounds are chosen on a validation block of the last VALIDATION origins of
    the training rows (time-ordered, never a random split), then refitted on all rows.
    With fewer than MIN_C3 rows before the validation block there is nothing to tune
    on, and C3 = B2 (zero correction), as settings say for too few known errors.
    Not in the registered settings (Tatu, 2026-12-16): features and errors are rounded to
    C3_DECIMALS and the validation error to 12 decimals, so near-ties resolve the same way
    on different machines; this lowers, but does not remove, the chance of a split flip."""
    from sklearn.ensemble import GradientBoostingRegressor
    if np.isnan(feats_now).any():          # previous B2 error unknown: no correction
        return np.zeros(len(feats_now))
    ok = ~np.isnan(feats_train).any(axis=1)
    feats_train, err_train, origin_train = feats_train[ok], err_train[ok], origin_train[ok]
    # Tatu, 2026-12-16: inputs rounded to C3_DECIMALS so that last-digit floating-point
    # differences between machines are much less likely to flip a tree split (CI recompute reproducibility)
    feats_train, err_train = np.round(feats_train, C3_DECIMALS), np.round(err_train, C3_DECIMALS)
    feats_now = np.round(feats_now, C3_DECIMALS)
    last = np.sort(np.unique(origin_train))[-VALIDATION:]
    val = np.isin(origin_train, last)
    if (~val).sum() < MIN_C3:
        return np.zeros(len(feats_now))
    best = (np.inf, 1, 1)
    for depth in (1, 2):
        m = GradientBoostingRegressor(max_depth=depth, learning_rate=0.05, n_estimators=300,
                                      random_state=SEED)
        m.fit(feats_train[~val], err_train[~val])
        errs, stall, best_here = [], 0, np.inf
        for k, pred in enumerate(m.staged_predict(feats_train[val]), start=1):
            e = round(float(np.abs(pred - err_train[val]).mean()), 12)
            errs.append(e)
            if e < best_here:
                best_here, stall = e, 0
            else:
                stall += 1
                if stall >= 20:
                    break
        k_best = int(np.argmin(errs)) + 1
        if errs[k_best - 1] < best[0]:
            best = (errs[k_best - 1], depth, k_best)
    _, depth, rounds = best
    m = GradientBoostingRegressor(max_depth=depth, learning_rate=0.05, n_estimators=rounds,
                                  random_state=SEED)
    m.fit(feats_train, err_train)
    return m.predict(feats_now)


# ----------------------------------------------------------------------------- E1 UC
E1_GRID_PERIODS = (6, 8, 12, 16, 24, 32, 48)   # cycle period in quarters (frequency 2*pi/period)
E1_GRID_DAMPING = (0.6, 0.8, 0.9, 0.97)        # cycle damping
def e1_code_fingerprint() -> str:
    """sha256 (first 12 hex) of e1's source, its grid, the statsmodels version and the
    pinned data (series id + payload sha256 from data/series.toml), so saved E1
    diagnostics can be checked against the code and data that produced them."""
    import hashlib
    import inspect
    import tomllib
    from pathlib import Path
    import statsmodels
    reg = tomllib.loads((Path(__file__).resolve().parents[2] / "data" / "series.toml")
                        .read_text())["series"]
    pins = sorted((k, v.get("sha256", "")) for k, v in reg.items() if v.get("vintage"))
    src = (inspect.getsource(e1) + repr((E1_GRID_PERIODS, E1_GRID_DAMPING))
           + statsmodels.__version__ + repr(pins))
    return hashlib.sha256(src.encode()).hexdigest()[:12]


def e1(o, target: str, start=None, return_fit=False):
    """Unobserved components: local linear trend + stochastic damped cycle + irregular,
    ML with the Kalman filter on the window; forecasts from the filtered state."""
    from statsmodels.tsa.statespace.structural import UnobservedComponents
    y = o.q[TARGETS[target]].loc[:o.T].dropna()
    if start is not None:
        y = y.loc[start:]
    from statsmodels.tools.sm_exceptions import ConvergenceWarning
    # Estimation (amended 2026-12-14, Tatu approved; settings [models.E1]): the free ML fit has several local optima
    # in the cycle's frequency and damping, and which one L-BFGS reached depended on the
    # CPU's BLAS kernel and on the level of the series. So frequency and damping are
    # chosen on a fixed grid by profile likelihood (the variances are ML at each grid
    # point), on y - y[0] (the model is location-invariant; centring removes
    # level-dependent rounding). The Kalman filter is then run on y itself at the chosen
    # parameters, and the forecast comes from the filtered state as before.
    z = y.to_numpy() - float(y.iloc[0])
    mod = UnobservedComponents(z, level="local linear trend", cycle=True,
                               stochastic_cycle=True, damped_cycle=True, irregular=True)
    best = None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)   # checked below and counted
        for per in E1_GRID_PERIODS:
            for rho in E1_GRID_DAMPING:
                with mod.fix_params({"frequency.cycle": 2 * np.pi / per, "damping.cycle": rho}):
                    r = mod.fit(disp=False, maxiter=500)
                if not np.isfinite(r.llf):                      # a failed grid point never wins
                    continue
                if best is None or r.llf > best.llf + 1e-6:   # ties keep the earlier point
                    best = r
    if best is None:
        raise RuntimeError(f"E1: no finite likelihood on the cycle grid at {o.T} for {target}")
    res = UnobservedComponents(y.to_numpy(), level="local linear trend", cycle=True,
                               stochastic_cycle=True, damped_cycle=True,
                               irregular=True).smooth(best.params)   # forecasts use the filtered state
    res.mle_retvals = best.mle_retvals                        # convergence of the chosen fit
    path = np.asarray(res.forecast(H))
    if return_fit:
        return path, res
    return path
