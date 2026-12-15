"""Competition round two: A2, A3 (settings.toml) and F1, F2, F3 (settings_r2.toml), run locally.

    from forecasting.competition.round2 import run
    run("expanding")   # or "rolling"

Same origins, windows, cut-offs and leakage rules as round one (settings.toml). Every
model is fitted at each origin on data published by the origin's cut-off, inside the
estimation window; scaling, imputation medians and tuning use the window only, with a
time-ordered validation block (never random splits). Writes
forecasts/competition/r2_<window>.csv: one row per (origin, model, target, step) with the
log-level forecast and, where the model gives one, its 10th and 90th percentiles.
"""
from __future__ import annotations

import os

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ.setdefault(_k, _v)

import tomllib  # noqa: E402
import warnings  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from forecasting.competition import models as M  # noqa: E402
from forecasting.competition.backtest import _start, library_versions, origins  # noqa: E402
from forecasting.competition.data import OWN_SA, at_origin, cutoff, full_data, stl_sa  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
S2 = tomllib.loads((ROOT / "forecasting" / "competition" / "settings_r2.toml").read_text())
OUT = ROOT / "forecasts" / "competition"
GROUPS = {"nowcast": [1, 2], "short": [3, 4, 5], "medium": list(range(6, 14))}
VAL = int(S2["round2"]["validation_quarters"])
SEED = int(S2["models"]["F2"]["seed"])
ROUND2_LOCAL = ["A2", "A3", "F1", "F2", "F3"]


# ----------------------------------------------------------------------------- data
def monthly_at_origin(full, T: pd.Period, start: pd.Period | None) -> pd.DataFrame:
    """Monthly log indicators published by T's cut-off (each with its own release lag),
    inside the window; Customs values seasonally adjusted with STL on these months only."""
    c = cutoff(T) - 1
    m0 = pd.Period(start, freq="Q").asfreq("M", "start") if start is not None else None
    cols = {}
    for col in M.INDICATORS:
        s = full.m[col]
        s = s[s.index <= c - full.lags[col]]
        if m0 is not None:
            s = s[s.index >= m0]
        if col in OWN_SA:
            s = stl_sa(s)
        cols[col] = s
    return pd.DataFrame(cols)


def f_features(o, mon: pd.DataFrame, lags: dict, target: str, start) -> pd.DataFrame:
    """F1/F2 features per quarter t of the window: each indicator's three monthly log
    changes in quarter t as published at t's cut-off (NaN if not yet published), and the
    target's dy_t, dy_{t-1}, yoy_t."""
    col = M.TARGETS[target]
    q = o.q.loc[start:] if start is not None else o.q
    y = q[col].loc[:o.T]
    dm = mon.diff()
    rows = {}
    for t in y.index:
        months = pd.period_range(t.asfreq("M", "start"), t.asfreq("M", "end"), freq="M")
        c = cutoff(t) - 1
        r = {}
        for ind in M.INDICATORS:
            for k, mm in enumerate(months):
                ok = mm in dm.index and mm <= c - lags[ind]
                r[f"{ind}_m{k + 1}"] = dm.at[mm, ind] if ok else np.nan
        rows[t] = r
    X = pd.DataFrame.from_dict(rows, orient="index")
    X["dy"] = y.diff()
    X["dy_l1"] = y.diff().shift(1)
    X["yoy"] = y - y.shift(4)
    return X


def pooled_rows(X: pd.DataFrame, y: pd.Series, steps: list[int], T: pd.Period):
    """Training rows (t, s) with outcome t+s published by T; returns features (+ step),
    target y_{t+s} - y_t and the outcome quarter of each row."""
    feats, tgt, oq = [], [], []
    for s in steps:
        for t in X.index:
            if t + s > T or t + s not in y.index or pd.isna(X.at[t, "dy"]):
                continue
            feats.append([*X.loc[t].to_numpy(dtype=float), s])
            tgt.append(float(y.loc[t + s] - y.loc[t]))
            oq.append(t + s)
    return np.array(feats), np.array(tgt), np.array(oq)


def split(oq: np.ndarray, T: pd.Period):
    """Time-ordered validation: rows whose outcome falls in the last VAL quarters up to T."""
    val = np.array([q > T - VAL for q in oq])
    return ~val, val


# ----------------------------------------------------------------------------- F1
def f1_group(Xtr, ytr, oq, xT_rows, T) -> np.ndarray:
    from sklearn.ensemble import HistGradientBoostingRegressor
    p = S2["models"]["F1"]
    tr, va = split(oq, T)

    def model(depth, n_iter=None):
        return HistGradientBoostingRegressor(
            loss="absolute_error", max_depth=depth, learning_rate=p["learning_rate"],
            max_iter=n_iter or p["max_iter"], min_samples_leaf=p["min_samples_leaf"],
            early_stopping=False, random_state=0)

    best = None
    if tr.sum() >= 20 and va.sum() >= 1:
        for d in p["max_depth"]:
            m = model(d).fit(Xtr[tr], ytr[tr])
            # early stopping on the time-ordered validation block: staged predictions
            errs = [np.abs(pr - ytr[va]).mean() for pr in m.staged_predict(Xtr[va])]
            k = int(np.argmin(errs))
            # stop when no gain for early_stop_rounds: take the first minimum within patience
            run_best, run_k = errs[0], 0
            for i, e in enumerate(errs):
                if e < run_best:
                    run_best, run_k = e, i
                elif i - run_k >= p["early_stop_rounds"]:
                    break
            k = run_k
            if best is None or errs[k] < best[0]:
                best = (errs[k], d, k + 1)
    d, n_iter = (best[1], best[2]) if best else (p["max_depth"][0], 100)
    m = model(d, n_iter).fit(Xtr, ytr)
    return m.predict(xT_rows)


# ----------------------------------------------------------------------------- F2
def _impute(Xtr, Xother):
    med = np.nanmedian(Xtr, axis=0)
    med = np.where(np.isnan(med), 0.0, med)
    fill = lambda A: np.where(np.isnan(A), med, A)  # noqa: E731
    return fill(Xtr), fill(Xother)


def qrf_quantiles(forest, Xtr, ytr, Xq, qs=(0.1, 0.5, 0.9)) -> np.ndarray:
    """Meinshausen (2006) weights: for each query row, the average over trees of
    1{same leaf} / leaf size over the training rows; weighted quantiles of ytr."""
    leaves_tr = forest.apply(Xtr)            # (n, trees)
    leaves_q = forest.apply(Xq)              # (k, trees)
    n, k = len(Xtr), len(Xq)
    W = np.zeros((k, n))
    for t in range(leaves_tr.shape[1]):
        same = leaves_q[:, t][:, None] == leaves_tr[:, t][None, :]     # (k, n)
        W += same / same.sum(axis=1, keepdims=True)
    W /= leaves_tr.shape[1]
    order = np.argsort(ytr, kind="stable")
    ys, cw = ytr[order], np.cumsum(W[:, order], axis=1)
    out = np.empty((k, len(qs)))
    for j, qq in enumerate(qs):
        idx = (cw < qq * cw[:, -1:]).sum(axis=1)
        out[:, j] = ys[np.minimum(idx, n - 1)]
    return out


def f2_group(Xtr, ytr, oq, xT_rows, T) -> np.ndarray:
    from sklearn.ensemble import RandomForestRegressor
    p = S2["models"]["F2"]
    tr, va = split(oq, T)

    def forest(leaf):
        return RandomForestRegressor(n_estimators=p["n_trees"], min_samples_leaf=leaf,
                                     max_features=1 / 3, random_state=SEED, n_jobs=1)

    leaf = p["min_samples_leaf"][1]
    if tr.sum() >= 20 and va.sum() >= 1:
        A, B = _impute(Xtr[tr], Xtr[va])
        errs = []
        for lf in p["min_samples_leaf"]:
            f = forest(lf).fit(A, ytr[tr])
            errs.append(np.abs(qrf_quantiles(f, A, ytr[tr], B, (0.5,))[:, 0] - ytr[va]).mean())
        leaf = p["min_samples_leaf"][int(np.argmin(errs))]
    A, B = _impute(Xtr, xT_rows)
    f = forest(leaf).fit(A, ytr)
    return qrf_quantiles(f, A, ytr, B)       # columns q10, q50, q90


# ----------------------------------------------------------------------------- F3
def legendre_basis(L: int, deg: int) -> np.ndarray:
    u = np.linspace(-1, 1, L)
    return np.column_stack([np.polynomial.legendre.Legendre.basis(k)(u) for k in range(deg + 1)])


def midas_rows(mon: pd.DataFrame, lags: dict, q: pd.Series, quarters) -> pd.DataFrame:
    """Per quarter t: for each indicator, its last `lags_months` monthly log changes counted
    back from its latest month published at t's cut-off, projected on Legendre weights."""
    p = S2["models"]["F3"]
    L, deg = p["lags_months"], p["legendre_degree"]
    P = legendre_basis(L, deg)
    dm = mon.diff()
    rows = {}
    for t in quarters:
        c = cutoff(t) - 1
        r = {}
        for ind in M.INDICATORS:
            last = c - lags[ind]
            idx = pd.period_range(last - (L - 1), last, freq="M")[::-1]   # lag 0 first
            v = dm[ind].reindex(idx).to_numpy()
            z = P.T @ v if not np.isnan(v).any() else np.full(deg + 1, np.nan)
            for k in range(deg + 1):
                r[f"{ind}_p{k}"] = z[k]
        rows[t] = r
    X = pd.DataFrame.from_dict(rows, orient="index")
    X["dy"] = q.diff().reindex(X.index)
    return X


def sgl_fit(Z: np.ndarray, y: np.ndarray, gsize: int, lam: float, alpha: float,
            n_unpen: int, b0: np.ndarray | None = None, iters: int = 1000,
            tol: float = 1e-6) -> np.ndarray:
    """Sparse-group lasso by FISTA. Z: standardised features; the first n_unpen columns are
    unpenalised (an intercept column of ones among them), the rest form consecutive groups
    of gsize columns. Objective:
    (1/2n)||y - Zb||^2 + lam[(1-alpha) sum_g sqrt(gsize)||b_g|| + alpha ||b||_1].
    b0: warm start (the previous point of the lambda path)."""
    n, k = Z.shape
    ZtZ, Zty = Z.T @ Z / n, Z.T @ y / n
    Lc = np.linalg.eigvalsh(ZtZ)[-1]
    b = np.zeros(k) if b0 is None else b0.copy()
    zk, tk = b.copy(), 1.0
    thr1, thr2 = alpha * lam / Lc, (1 - alpha) * lam * np.sqrt(gsize) / Lc
    for _ in range(iters):
        v = zk - (ZtZ @ zk - Zty) / Lc
        w = np.sign(v[n_unpen:]) * np.maximum(np.abs(v[n_unpen:]) - thr1, 0)
        W = w.reshape(-1, gsize)
        nrm = np.linalg.norm(W, axis=1, keepdims=True)
        W = np.where(nrm > thr2, (1 - thr2 / np.where(nrm > 0, nrm, 1)) * W, 0)
        nb = np.concatenate([v[:n_unpen], W.ravel()])
        tn = (1 + np.sqrt(1 + 4 * tk * tk)) / 2
        zk = nb + (tk - 1) / tn * (nb - b)
        done = np.max(np.abs(nb - b)) < tol
        b, tk = nb, tn
        if done:
            break
    return b


def sgl_lambda_max(Z, y, gsize, alpha, n_unpen) -> float:
    """Smallest lambda at which every penalised group is zero: residual r of the
    unpenalised least-squares fit, c_g = Z_g'r/n; group g is zero iff
    ||S(c_g, alpha*lam)|| <= (1-alpha) sqrt(gsize) lam (S = soft threshold), found by
    bisection per group; the maximum over groups."""
    U = Z[:, :n_unpen]
    r = y - U @ np.linalg.lstsq(U, y, rcond=None)[0]
    C = (Z[:, n_unpen:].T @ r / len(y)).reshape(-1, gsize)
    out = 0.0
    for c in C:
        zero = lambda lam: (np.linalg.norm(np.sign(c) * np.maximum(np.abs(c) - alpha * lam, 0))  # noqa: E731
                            <= (1 - alpha) * np.sqrt(gsize) * lam)
        lo, hi = 0.0, float(np.abs(c).max()) / max(alpha, 1e-12) + 1e-12
        for _ in range(80):
            mid = (lo + hi) / 2
            lo, hi = (lo, mid) if zero(mid) else (mid, hi)
        out = max(out, hi)
    return out


def f3_step(Xq: pd.DataFrame, y: pd.Series, s: int, T: pd.Period) -> float:
    p = S2["models"]["F3"]
    deg1 = p["legendre_degree"] + 1
    ok = Xq.dropna()
    rows = [t for t in ok.index if t + s <= T and t + s in y.index and t != T]
    if T not in ok.index:
        raise ValueError(f"F3: incomplete MIDAS row at the origin {T}")
    Xtr = ok.loc[rows].to_numpy(); ytr = np.array([y.loc[t + s] - y.loc[t] for t in rows])
    oq = np.array([t + s for t in rows])
    names = list(ok.columns)
    pen = [i for i, c in enumerate(names) if c != "dy"]
    unp = [names.index("dy")]

    def design(A, mu, sd):
        Zs = (A - mu) / sd
        return np.column_stack([np.ones(len(A)), Zs[:, unp], Zs[:, pen]])

    def prep(Atr, ytr_):
        mu, sd = Atr.mean(0), Atr.std(0, ddof=0)
        sd[sd == 0] = 1
        Z = design(Atr, mu, sd)
        return Z, mu, sd, sgl_lambda_max(Z, ytr_, deg1, p["alpha_mix"], 2)

    def path(Atr, ytr_, Aq, fracs):
        """Predictions at Aq along the lambda path, largest lambda first (warm starts)."""
        Z, mu, sd, lmax = prep(Atr, ytr_)
        Zq = design(Aq, mu, sd)
        out, b = {}, None
        for f in sorted(fracs, reverse=True):
            b = sgl_fit(Z, ytr_, deg1, f * lmax, p["alpha_mix"], 2, b0=b)
            out[f] = Zq @ b
        return out

    grid = list(np.logspace(-4, 0, 13))
    tr, va = split(oq, T)
    frac = grid[len(grid) // 2]
    if tr.sum() >= 20 and va.sum() >= 1:
        pv = path(Xtr[tr], ytr[tr], Xtr[va], grid)
        errs = [np.abs(pv[f] - ytr[va]).mean() for f in grid]
        frac = grid[int(np.argmin(errs))]
    # refit on every row along the path down to the chosen lambda (same warm-start route)
    full_path = path(Xtr, ytr, ok.loc[[T]].to_numpy(), [f for f in grid if f >= frac])
    return float(full_path[frac][0])


# ----------------------------------------------------------------------------- per origin
def origin_forecasts_r2(full, T: pd.Period, window: str) -> list[tuple]:
    start = _start(window, T)
    o = at_origin(full, T, start)
    mon = monthly_at_origin(full, T, start)
    rows = []
    for tgt, col in M.TARGETS.items():
        q = (o.q.loc[start:] if start is not None else o.q)[col].loc[:T]
        yT = float(q.loc[T])
        X = f_features(o, mon, full.lags, tgt, start)
        xT = X.loc[T].to_numpy(dtype=float)
        for g, steps in GROUPS.items():
            Xtr, ytr, oq = pooled_rows(X.loc[X.index < T], q, steps, T)
            xq = np.array([[*xT, s] for s in steps])
            p1 = f1_group(Xtr, ytr, oq, xq, T)
            p2 = f2_group(Xtr, ytr, oq, xq, T)
            for i, s in enumerate(steps):
                rows.append((str(T), window, tgt, "F1", s, str(T + s), yT + p1[i], np.nan, np.nan))
                rows.append((str(T), window, tgt, "F2", s, str(T + s), yT + p2[i, 1],
                             yT + p2[i, 0], yT + p2[i, 2]))
        p3 = a3_target(o, tgt, start)
        for s in range(1, M.H + 1):
            rows.append((str(T), window, tgt, "A3", s, str(T + s), p3[s - 1], np.nan, np.nan))
        Xm = midas_rows(mon, full.lags, q, q.index)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            for s in range(1, M.H + 1):
                rows.append((str(T), window, tgt, "F3", s, str(T + s), yT + f3_step(Xm, q, s, T),
                             np.nan, np.nan))
    for tgt, path in a2(full, T, start).items():
        for s in range(1, M.H + 1):
            rows.append((str(T), window, tgt, "A2", s, str(T + s), path[s - 1], np.nan, np.nan))
    return rows


_FULL = None


def _one(args):
    global _FULL
    if _FULL is None:
        _FULL = full_data()
    T, window = args
    return origin_forecasts_r2(_FULL, T, window)


def run(window: str, verbose: bool = False, only=None, workers: int = 4) -> pd.DataFrame:
    """Origins run in parallel processes (each single-threaded); results are collected in
    origin order, so the output does not depend on the number of workers."""
    from concurrent.futures import ProcessPoolExecutor
    full = full_data()
    todo = [(T, window) for T in origins(full) if only is None or T in only]
    rows = []
    if workers > 1 and len(todo) > 1:
        with ProcessPoolExecutor(workers) as ex:
            for (T, _), r in zip(todo, ex.map(_one, todo)):
                rows += r
                if verbose:
                    print(T, flush=True)
    else:
        for T, w in todo:
            rows += origin_forecasts_r2(full, T, w)
            if verbose:
                print(T, flush=True)
    df = pd.DataFrame(rows, columns=["origin", "window", "target", "model", "step", "period",
                                     "log_forecast", "q10", "q90"])
    if only is None:
        OUT.mkdir(parents=True, exist_ok=True)
        df.to_csv(OUT / f"r2_{window}.csv", index=False, float_format="%.17g")
        sums = {m: float(df[df["model"] == m]["log_forecast"].sum()) for m in df["model"].unique()}
        (OUT / f"r2_{window}.meta.toml").write_text(
            "[sum_log_forecast]\n" + "".join(f"{m} = {v!r}\n" for m, v in sums.items())
            + "\n[libraries]\n" + "".join(f'{k} = "{v}"\n' for k, v in library_versions().items()))
    return df


# ----------------------------------------------------------------------------- A2
A2_BLOCKS = {"global": ["world_trade", "ea_imports", "ip_deu", "ip_swe", "ip_usa", "ip_nld",
                        "ip_chn", "ip_nor", "ip_pol", "ip_gbr"],
             "finland": ["cust_x", "cust_m", "ip_fin", "price_x", "price_m"]}


def a2(full, T: pd.Period, start) -> dict:
    """A2 mixed-frequency dynamic factor model (settings.toml [models.A2]; statsmodels
    DynamicFactorMQ, EM). Monthly block series in log changes as published by T's cut-off,
    the four quarterly targets in log changes up to T, one factor per block, factor VAR(2),
    AR(1) idiosyncratic terms; the quarterly targets load on both factors. One model per
    origin for the four targets (they share the monthly panel). Returns {target: path}."""
    from statsmodels.tsa.statespace.dynamic_factor_mq import DynamicFactorMQ
    s = tomllib.loads((ROOT / "forecasting" / "competition" / "settings.toml").read_text())["models"]["A2"]
    mon = monthly_at_origin(full, T, start)
    cols = A2_BLOCKS["global"] + A2_BLOCKS["finland"]
    xm = mon[cols].diff() * 100
    q0 = start if start is not None else full.q.index[0]
    yq = (full.q[list(TARGETS_ORDER)].loc[q0:T].diff() * 100).iloc[1:]
    # the monthly sample starts with the first quarter of the quarterly sample
    # estimation starts in the first quarter in which every series exists (settings.toml
    # [backtest] estimation_start rule)
    first = max(xm[c].first_valid_index() for c in cols).asfreq("Q")
    first = max(first + 1, yq.index[0])
    yq = yq.loc[first:]
    xm = xm.loc[first.asfreq("M", "start"):]
    xm = xm.reindex(pd.period_range(xm.index[0], cutoff(T) - 1, freq="M"))   # regular monthly index
    yq.index = pd.PeriodIndex(yq.index, freq="Q")
    # one monthly array: monthly series, then the quarterly targets in the third month of
    # their quarter (statsmodels' layout for k_endog_monthly with numpy input)
    qm = pd.DataFrame(np.nan, index=xm.index, columns=yq.columns)
    for q_, row in yq.iterrows():
        m3 = q_.asfreq("M", "end")
        if m3 in qm.index:
            qm.loc[m3] = row.to_numpy()
    names = cols + list(yq.columns)
    factors = {f"y{i + 1}": ["global"] if c in A2_BLOCKS["global"] else ["finland"]
               for i, c in enumerate(cols)}               # statsmodels names numpy columns y1, y2, ...
    for j in range(len(yq.columns)):
        factors[f"y{len(cols) + j + 1}"] = ["global", "finland"]
    endog = np.column_stack([xm.to_numpy(), qm.to_numpy()])
    # standardised here with the window's own means and standard deviations (statsmodels'
    # built-in standardisation gives NaN for numpy input with missing values)
    mu, sd = np.nanmean(endog, axis=0), np.nanstd(endog, axis=0)
    sd[~(sd > 0)] = 1.0
    endog = (endog - mu) / sd
    mod = DynamicFactorMQ(endog, k_endog_monthly=len(cols), factors=factors,
                          factor_orders=s["factor_var_lags"], idiosyncratic_ar1=True,
                          standardize=False)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = mod.fit(maxiter=s["em_max_iter"], tolerance=s["em_tol"], disp=False)
    last_m = xm.index[-1]
    end_m = (T + M.H).asfreq("M", "end")
    fc = pd.DataFrame(np.asarray(res.forecast(steps=(end_m - last_m).n)) * sd + mu, columns=names,
                      index=pd.period_range(last_m + 1, end_m, freq="M"))
    out = {}
    for tgt, col in M.TARGETS.items():
        g = [float(fc.loc[(T + s).asfreq("M", "end"), col]) / 100 for s in range(1, M.H + 1)]
        out[tgt] = float(full.q[col].loc[T]) + np.cumsum(g)
    return out


TARGETS_ORDER = {c: c for c in M.TARGETS.values()}


# ----------------------------------------------------------------------------- A3
def _ridge(XtX, Xty, lam, p):
    """Ridge with an unpenalised intercept (first column)."""
    P = np.eye(p) * lam
    P[0, 0] = 0.0
    return np.linalg.solve(XtX + P + 1e-10 * np.eye(p), Xty)


def mrf_tree(X, S, y, lam, min_leaf, rng, mtry):
    """One Macroeconomic Random Forest tree (Goulet Coulombe): splits on the state
    variables S, a ridge regression of y on X in every node; the split minimises the sum
    of the children's ridge residual sums of squares. Candidate split points are the
    deciles of each sampled state variable. Returns a list of (conditions, beta) leaves."""
    n, p = X.shape
    leaves = []
    stack = [(np.arange(n), [])]
    while stack:
        idx, cond = stack.pop()
        best = None
        if len(idx) >= 2 * min_leaf:
            Xi, yi = X[idx], y[idx]
            outer = Xi[:, :, None] * Xi[:, None, :]          # (m, p, p)
            xy = Xi * yi[:, None]
            for v in rng.choice(S.shape[1], size=mtry, replace=False):
                sv = S[idx, v]
                o = np.argsort(sv, kind="stable")
                cXX, cXy, cyy = np.cumsum(outer[o], 0), np.cumsum(xy[o], 0), np.cumsum(yi[o] ** 2)
                tXX, tXy, tyy = cXX[-1], cXy[-1], cyy[-1]
                for qq in np.unique(np.quantile(sv, np.linspace(0.1, 0.9, 9))):
                    k = int(np.searchsorted(sv[o], qq, side="right"))   # left = first k rows
                    if k < min_leaf or len(idx) - k < min_leaf:
                        continue
                    bl = _ridge(cXX[k - 1], cXy[k - 1], lam, p)
                    br = _ridge(tXX - cXX[k - 1], tXy - cXy[k - 1], lam, p)
                    sse = (cyy[k - 1] - 2 * bl @ cXy[k - 1] + bl @ cXX[k - 1] @ bl
                           + (tyy - cyy[k - 1]) - 2 * br @ (tXy - cXy[k - 1]) + br @ (tXX - cXX[k - 1]) @ br)
                    if best is None or sse < best[0]:
                        best = (sse, v, qq)
        if best is None:
            Xi, yi = X[idx], y[idx]
            leaves.append((cond, _ridge(Xi.T @ Xi, Xi.T @ yi, lam, p)))
            continue
        _, v, qq = best
        left = idx[S[idx, v] <= qq]
        right = idx[S[idx, v] > qq]
        stack.append((left, cond + [(v, qq, True)]))
        stack.append((right, cond + [(v, qq, False)]))
    return leaves


def mrf_predict(trees, X, S):
    out = np.zeros(len(X))
    for leaves in trees:
        for i in range(len(X)):
            for cond, beta in leaves:
                if all((S[i, v] <= qq) == le for v, qq, le in cond):
                    out[i] += X[i] @ beta
                    break
    return out / len(trees)


BLOCK = 8   # quarters per bootstrap block


def mrf_fit(X, S, y, lam, n_trees, min_leaf, seed, quarters=None):
    """Forest: each tree on a moving-block bootstrap over quarters (blocks of BLOCK
    consecutive quarters, every row of a drawn quarter included, so the steps pooled in a
    horizon group stay together); split points at deciles of a third of the state
    variables. quarters: the row's quarter (ordinal); None = rows are consecutive quarters."""
    rng = np.random.default_rng(seed)
    q = np.arange(len(y)) if quarters is None else np.asarray(quarters)
    uq = np.unique(q)
    nq = len(uq)
    mtry = max(1, S.shape[1] // 3)
    rows_of = {u: np.flatnonzero(q == u) for u in uq}
    trees = []
    for _ in range(n_trees):
        starts = rng.integers(0, max(1, nq - BLOCK + 1), size=int(np.ceil(nq / BLOCK)))
        picked = np.concatenate([uq[s0:s0 + BLOCK] for s0 in starts])[:nq]
        b = np.concatenate([rows_of[u] for u in picked])
        trees.append(mrf_tree(X[b], S[b], y[b], lam, min_leaf, rng, mtry))
    return trees


def a3_design(Z: pd.DataFrame, dy: pd.Series, rows_t, steps_of_rows, sel, pca):
    """X = (1, dy_t, G_t), S = (dy_{t-1}, G_{t-1}, dy_{t-2}, trend, step)."""
    Zs = Z[sel].dropna()
    G = pd.DataFrame(pca.transform(Zs.to_numpy()), index=Zs.index)
    Xs, Ss = [], []
    for t, s in zip(rows_t, steps_of_rows):
        g, g1 = G.loc[t].to_numpy(), G.loc[t - 1].to_numpy()
        Xs.append([1.0, dy.loc[t], *g])
        Ss.append([dy.loc[t - 1], *g1, dy.loc[t - 2], float(t.ordinal), float(s)])
    return np.array(Xs), np.array(Ss)


def a3_target(o, target: str, start) -> np.ndarray:
    """A3 three-step machine learning (settings.toml [models.A3]) at origin T: LARS keeps k
    indicators, PCA keeps r factors, a Macroeconomic Random Forest maps factors and the
    target's own change to the h-step change. Pooled per horizon group (step as a state
    variable). Tuning, all on the time-ordered validation block inside the window: k and r
    with the forest's linear core (one leaf, ridge lambda 1), then the forest's ridge
    lambda."""
    from sklearn.decomposition import PCA
    from sklearn.linear_model import Lars
    p = tomllib.loads((ROOT / "forecasting" / "competition" / "settings.toml").read_text())["models"]["A3"]
    col = M.TARGETS[target]
    q = M._panel(o, start)
    T = o.T
    D = q[M.INDICATORS].diff()
    dy = q[col].diff()
    ok = D.dropna().index.intersection(dy.dropna().index)
    ok = ok[ok >= ok[0] + 2]                          # two lags for the state variables
    y = q[col]
    out = np.empty(M.H)
    for g, steps in GROUPS.items():
        rows = [(t, s) for s in steps for t in ok if t < T and t + s <= T]
        rt = [t for t, _ in rows]; rs = [s for _, s in rows]
        rq = np.array([t.ordinal for t in rt])
        yy = np.array([y.loc[t + s] - y.loc[t] for t, s in rows])
        oq = np.array([t + s for t, s in rows])
        tr, va = split(oq, T)

        def build(mask_rows, k, r):
            fit_t = sorted({rt[i] for i in np.where(mask_rows)[0]})
            mu, sd = D.loc[fit_t].mean(), D.loc[fit_t].std(ddof=0).replace(0, 1)
            Z = (D - mu) / sd
            Zr = Z.loc[[rt[i] for i in np.where(mask_rows)[0]]].to_numpy()
            lars = Lars(n_nonzero_coefs=min(k, Z.shape[1])).fit(Zr, yy[mask_rows])
            sel = [M.INDICATORS[j] for j in np.flatnonzero(lars.coef_)] or [M.INDICATORS[0]]
            pca = PCA(n_components=min(r, len(sel))).fit(Z.loc[fit_t, sel].to_numpy())
            return Z, sel, pca

        best_kr, lam = (p["lars_k"][0], p["pca_r"][0]), p["mrf_ridge_lambda"][1]
        if tr.sum() >= 30 and va.sum() >= 1:
            errs = {}
            for k in p["lars_k"]:
                for r in p["pca_r"]:
                    Z, sel, pca = build(tr, k, r)
                    X, S = a3_design(Z, dy, rt, rs, sel, pca)
                    b = _ridge(X[tr].T @ X[tr], X[tr].T @ yy[tr], 1.0, X.shape[1])
                    errs[(k, r)] = np.abs(X[va] @ b - yy[va]).mean()
            best_kr = min(errs, key=errs.get)
            Z, sel, pca = build(tr, *best_kr)
            X, S = a3_design(Z, dy, rt, rs, sel, pca)
            e2 = []
            for lm in p["mrf_ridge_lambda"]:
                f = mrf_fit(X[tr], S[tr], yy[tr], lm, p["mrf_trees"], p["mrf_min_leaf"], SEED, rq[tr])
                e2.append(np.abs(mrf_predict(f, X[va], S[va]) - yy[va]).mean())
            lam = p["mrf_ridge_lambda"][int(np.argmin(e2))]
        allm = np.ones(len(rows), bool)
        Z, sel, pca = build(allm, *best_kr)
        X, S = a3_design(Z, dy, rt, rs, sel, pca)
        f = mrf_fit(X, S, yy, lam, p["mrf_trees"], p["mrf_min_leaf"], SEED, rq)
        XT, ST = a3_design(Z, dy, [T] * len(steps), steps, sel, pca)
        pr = mrf_predict(f, XT, ST)
        for i, s in enumerate(steps):
            out[s - 1] = y.loc[T] + pr[i]
    return out
