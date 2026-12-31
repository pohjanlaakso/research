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

import json
import os

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ.setdefault(_k, _v)

import tomllib  # noqa: E402
from pathlib import Path  # noqa: E402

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


def origin_forecasts(full, T: pd.Period, window: str, b2hist: dict, counts: dict,
                     draws: int | None = None, b1_fit: dict | None = None) -> dict:
    """Every round-one model's log forecasts at origin T: {target: {model: path}}.
    b2hist holds B2's earlier paths and C3 features by side and origin (origins < T);
    it is updated with T's. counts collects b3_fallbacks, io_fallbacks, bis_fallbacks, b1_opt_failed, e1_nonconverged."""
    start = _start(window, T)
    o = at_origin(full, T, start)     # rolling: own seasonal adjustment on the window only
    counts["io_fallbacks"] = counts.get("io_fallbacks", 0) + int(o.io is None)
    counts["bis_fallbacks"] = counts.get("bis_fallbacks", 0) + int(o.bis is None)
    b1p = M.b1(o, start=start, draws=M.DRAWS if draws is None else draws, stored=b1_fit)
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
    """Fit B1 at every origin and store the optima (see models.b1, `stored`)."""
    full = full_data()
    fits = {w: {str(T): M.b1(at_origin(full, T, _start(w, T)), start=_start(w, T),
                             draws=2).attrs["fit"] for T in origins(full)}
            for w in ("expanding", "rolling")}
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
