"""Backtest and forecast of the competition, round 1 (settings.toml).

    from forecasting.competition.backtest import run
    run("expanding")   # or "rolling"

For every origin T from settings' first_origin to the latest published quarter, and
for one window type, fits every round-1 model on `data.at_origin(T)` only and stores
log-level forecasts for steps 1..13. The last origin (the latest published quarter) is
the live forecast. Writes forecasts/competition/<window>.csv with one row per
(origin, model, target, step).
"""
from __future__ import annotations

import contextlib
import json
import os

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ.setdefault(_k, _v)

import tomllib  # noqa: E402
from pathlib import Path  # noqa: E402
from types import SimpleNamespace  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from forecasting.competition import models as M  # noqa: E402
from forecasting.competition.data import at_origin, full_data  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SETTINGS = ROOT / "forecasting" / "competition" / "settings.toml"
OUT = ROOT / "forecasts" / "competition"
B1_FITS = OUT / "r1_b1_fits.json"    # written by forecasts/competition/r1_b1_fits.py
ROUND1 = ["BENCH", "B1", "B2", "B3", "C3", "D1", "D2", "D3", "E1"]  # E1 by amendment (Tatu, 2026-12-11)
SIDE = {"FI_EXP_VOL_SA": "x", "FI_EXP_VAL_SA": "x", "FI_IMP_VOL_SA": "m", "FI_IMP_VAL_SA": "m"}
VOLCOL = {"x": "x_vol", "m": "m_vol"}


def settings() -> dict:
    return tomllib.loads(SETTINGS.read_text())


def origins(full) -> list[pd.Period]:
    s = settings()["backtest"]
    last = full.q["x_vol"].dropna().index.max()
    return list(pd.period_range(s["first_origin"], last, freq="Q"))


def _start(window: str, T: pd.Period) -> pd.Period | None:
    if window == "expanding":
        return None
    return T - (settings()["backtest"]["rolling_quarters"] - 1)


def c3_features(o, side, beta, prev_err, start=None) -> np.ndarray:
    """C3 inputs at origin T, one row per step: the step, B2's regressors known at T
    (error-correction term with B2's long-run coefficients, the latest changes of y and
    of both drivers and their lags) and B2's previous known one-step error."""
    y, a, b = M.SPEC[side]
    q = M.fill_edge(o.q.loc[start:] if start is not None else o.q,
                    ["fdem", "q_comp", "d_imp", "rel_pm"], o.T)
    T = o.T
    lr = -beta[2:4] / beta[1]
    ec = q[y].loc[T] - lr[0] * q[a].loc[T] - lr[1] * q[b].loc[T]
    d = lambda c, k: q[c].loc[T - k] - q[c].loc[T - k - 1]  # noqa: E731
    base = [ec, d(y, 0), d(a, 0), d(a, 1), d(b, 0), d(b, 1), prev_err]
    return np.array([[s] + base for s in range(1, M.H + 1)])


def c3_training(hist: dict, y: pd.Series, T: pd.Period, start=None):
    """Training rows for C3 at origin T: B2's errors whose outcome quarter is published
    by T (origin + step <= T), from origins inside the window."""
    X, e, org = [], [], []
    for oo, (pth, fts) in hist.items():
        if oo >= T or (start is not None and oo < start):
            continue
        for s in range(1, M.H + 1):
            if oo + s <= T:
                X.append(fts[s - 1]); e.append(float(y.loc[oo + s] - pth[s - 1])); org.append(oo.ordinal)
    return np.array(X), np.array(e), np.array(org)


# Largest gap (log points of marginal likelihood) allowed between a fresh optimum and a stored
# one: twice the largest gap seen between processors. It checks that the stored point is an
# optimum, not that a fresh fit finds the same hyperparameters (the optimum is flat).
FIT_TOL = 1e-3


@contextlib.contextmanager
def b1_optimiser(stored: dict | None = None, label: str = "", out: dict | None = None):
    """Within this block B1's optimiser still fits, then hands models.b1 the `stored` optimum.

    The optimum is flat in some directions, so its location depends on the processor (numpy's
    AVX-512 code rounds differently). `stored` = {"v", "nll", "opt_success"} from an earlier fit.
    Raises if the stored point has another objective value on this data, or if the fresh optimum
    differs from it by more than FIT_TOL. Without `stored` the fit is unchanged and its optimum
    is written to `out`. The optimiser is swapped here because the DSGE's saved posterior is tied
    to the exact text of models.py (dsge/meta.py): editing that file would void it."""
    if stored is None and out is None:
        yield
        return
    real, best = M.optimize, {}

    def minimize(fun, x0, **kw):
        """Called by models.b1 once, and again to polish when the first search failed."""
        if stored is not None and best:
            return real.OptimizeResult(x=np.array(stored["v"]), fun=stored["nll"], success=False)
        res = real.minimize(fun, x0, **kw)
        if not best or res.fun < best["nll"]:     # the rule models.b1 uses to keep the polish
            best.update(v=[float(a) for a in res.x], nll=float(res.fun), opt_success=bool(res.success))
        if stored is None:
            return res
        if not res.success:       # same polish as models.b1, so that the fresh fit is complete
            alt = real.minimize(fun, res.x, method="Powell", bounds=kw["bounds"],
                                options={"xtol": 1e-6, "ftol": 1e-10, "maxfev": 20000})
            best["nll"] = min(best["nll"], float(alt.fun))
        now = float(fun(np.array(stored["v"]))) if len(stored["v"]) == len(x0) else np.nan
        if not abs(now - stored["nll"]) < 1e-6:
            raise ValueError(f"B1 at {label}: stored fit does not belong to this data "
                             f"(objective {now}, stored {stored['nll']})")
        if abs(best["nll"] - stored["nll"]) > FIT_TOL:
            raise ValueError(f"B1 at {label}: fresh optimum {best['nll']} and stored fit "
                             f"{stored['nll']} differ by more than {FIT_TOL}")
        return real.OptimizeResult(x=np.array(stored["v"]), fun=stored["nll"],
                                   success=stored["opt_success"])

    M.optimize = SimpleNamespace(minimize=minimize)
    try:
        yield
    finally:
        M.optimize = real
        if out is not None:
            out.update(best)


def origin_forecasts(full, T: pd.Period, window: str, b2hist: dict, counts: dict,
                     draws: int | None = None, b1_fit: dict | None = None) -> dict:
    """Every round-one model's log forecasts at origin T: {target: {model: path}}.
    b2hist holds B2's earlier paths and C3 features by side and origin (origins < T);
    it is updated with T's. counts collects b3_fallbacks, io_fallbacks, bis_fallbacks, b1_opt_failed, e1_nonconverged."""
    start = _start(window, T)
    o = at_origin(full, T, start)     # rolling: own seasonal adjustment on the window only
    counts["io_fallbacks"] = counts.get("io_fallbacks", 0) + int(o.io is None)
    counts["bis_fallbacks"] = counts.get("bis_fallbacks", 0) + int(o.bis is None)
    with b1_optimiser(stored=b1_fit, label=f"{window} {T}"):
        b1p = M.b1(o, start=start, draws=M.DRAWS if draws is None else draws)
    counts["b1_opt_failed"] = counts.get("b1_opt_failed", 0) + int(not b1p.attrs.get("opt_success", True))
    vol = {}
    for side in ("x", "m"):
        vol[("B2", side)] = M.b2(o, side, b1p, start)
        path, used = M.b3(o, side, b1p, start)
        counts["b3_fallbacks"] = counts.get("b3_fallbacks", 0) + int(not used)
        vol[("B3", side)] = path
        # C3: boosting on B2's errors known at T (outcome published by T)
        y = o.q[VOLCOL[side]]
        prev = b2hist[side].get(T - 1)
        prev_err = float(y.loc[T] - prev[0][0]) if prev is not None else np.nan   # unknown, not zero
        _, beta, _ = M.b2(o, side, b1p, start, return_fit=True)
        feats_now = c3_features(o, side, beta, prev_err, start)
        Xtr, etr, otr = c3_training(b2hist[side], y, T, start)
        corr = (M.c3_correction(Xtr, etr, feats_now, otr)
                if len(etr) >= settings()["models"]["C3"]["min_training_errors"]
                else np.zeros(M.H))
        vol[("C3", side)] = vol[("B2", side)] + corr
        b2hist[side][T] = (vol[("B2", side)], feats_now)
    out = {}
    for tgt, col in M.TARGETS.items():
        side = SIDE[tgt]
        fc = {"BENCH": M.bench(o, tgt, start), "B1": b1p[col].to_numpy()}
        for mdl in ("B2", "B3", "C3"):
            fc[mdl] = M.ecm_target(vol[(mdl, side)], tgt, b1p)
        for k in ("D1", "D2", "D3"):
            fc[k] = M.dlin(o, tgt, k, start)
        path, res = M.e1(o, tgt, start, return_fit=True)
        counts["e1_nonconverged"] = counts.get("e1_nonconverged", 0) + int(not res.mle_retvals.get("converged", True))
        fc["E1"] = path
        out[tgt] = fc
    return out


def library_versions() -> dict:
    """Python and the numerical library versions in use (pinned in requirements.txt)."""
    import platform

    import numpy
    import scipy
    import sklearn
    import statsmodels
    return {"python": platform.python_version(), "numpy": numpy.__version__,
            "pandas": pd.__version__, "scipy": scipy.__version__,
            "scikit-learn": sklearn.__version__, "statsmodels": statsmodels.__version__}


def _pinned_versions() -> dict:
    """The libraries pinned in requirements.txt; Python's patch release differs between machines."""
    return {k: v for k, v in library_versions().items() if k != "python"}


def write_b1_fits() -> None:
    """Fit B1 at every origin and store the optima (see b1_optimiser)."""
    full = full_data()
    fits = {}
    for w in ("expanding", "rolling"):
        fits[w] = {}
        for T in origins(full):
            start, fit = _start(w, T), {}
            with b1_optimiser(out=fit):
                M.b1(at_origin(full, T, start), start=start, draws=2)
            fits[w][str(T)] = fit
    fits["libraries"] = _pinned_versions()
    B1_FITS.write_text(json.dumps(fits, indent=1) + "\n")


def run(window: str, verbose: bool = False) -> pd.DataFrame:
    full = full_data()
    stored = json.loads(B1_FITS.read_text())
    if stored["libraries"] != _pinned_versions():
        raise RuntimeError(f"{B1_FITS.name} was fitted with {stored['libraries']}, this is "
                           f"{_pinned_versions()}: rerun r1_b1_fits.py and record round one again")
    fits = stored[window]
    missing = [str(T) for T in origins(full) if str(T) not in fits]
    if missing:
        raise RuntimeError(f"{B1_FITS.name} has no fit for {missing}: rerun r1_b1_fits.py")
    rows = []
    b2hist = {"x": {}, "m": {}}      # origin -> (volume path, features per step)
    counts = {"b3_fallbacks": 0, "io_fallbacks": 0, "e1_nonconverged": 0, "bis_fallbacks": 0,
              "b1_opt_failed": 0}
    for T in origins(full):
        for tgt, fc in origin_forecasts(full, T, window, b2hist, counts,
                                        b1_fit=fits[str(T)]).items():
            for mdl, path in fc.items():
                for s in range(1, M.H + 1):
                    rows.append((str(T), window, tgt, mdl, s, str(T + s), float(path[s - 1])))
        if verbose:
            print(T, flush=True)
    df = pd.DataFrame(rows, columns=["origin", "window", "target", "model", "step",
                                     "period", "log_forecast"])
    df.attrs.update(counts)
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / f"{window}.csv", index=False, float_format="%.17g")
    sums = {m: float(df[df["model"] == m]["log_forecast"].sum()) for m in df["model"].unique()}
    (OUT / f"{window}.meta.toml").write_text(
        "".join(f"{k} = {v}\n" for k, v in counts.items())
        + "\n[sum_log_forecast]   # check sums of this CSV, read by hyptest.check_csv\n"
        + "".join(f"{m} = {v!r}\n" for m, v in sums.items())
        + "\n[libraries]   # versions this CSV was computed with, checked against requirements.txt\n"
        + "".join(f'{k} = "{v}"\n' for k, v in library_versions().items()))
    return df
