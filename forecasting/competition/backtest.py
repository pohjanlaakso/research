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
ROUND1 = ["BENCH", "B1", "B2", "B3", "C3", "D1", "D2", "D3"]  # E1 joins after its registration amendment (Tatu, 2026-12-11)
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


def _c3_features(o, side, step, e1, start=None):
    _, a, b = M.SPEC[side]
    q = M.fill_edge(o.q.loc[start:] if start is not None else o.q,
                    ["fdem", "q_comp", "d_imp", "rel_pm"], o.T)
    da = q[a].loc[o.T] - q[a].loc[o.T - 1]
    db = q[b].loc[o.T] - q[b].loc[o.T - 1]
    dy = q[VOLCOL[side]].loc[o.T] - q[VOLCOL[side]].loc[o.T - 1]
    return [step, da, db, dy, e1]


def run(window: str, verbose: bool = False) -> pd.DataFrame:
    full = full_data()
    rows = []
    b2hist = {"x": {}, "m": {}}      # origin -> (volume path, features per step)
    b3_fallbacks = 0
    for T in origins(full):
        o = at_origin(full, T)
        start = _start(window, T)
        b1p = M.b1(o, start=start)
        vol = {}
        for side in ("x", "m"):
            vol[("B2", side)] = M.b2(o, side, b1p, start)
            path, used = M.b3(o, side, b1p, start)
            b3_fallbacks += int(not used)
            vol[("B3", side)] = path
            # C3: boosting on B2's errors known at T (outcome published by T)
            ycol = VOLCOL[side]
            y = o.q[ycol]
            prev = b2hist[side].get(T - 1)
            e1 = float(y.loc[T] - prev[0][0]) if prev is not None else 0.0
            feats_now = np.array([_c3_features(o, side, s, e1, start) for s in range(1, M.H + 1)])
            Xtr, etr = [], []
            for oo, (pth, fts) in b2hist[side].items():
                if start is not None and oo < start:
                    continue
                for s in range(1, M.H + 1):
                    if oo + s <= T:
                        Xtr.append(fts[s - 1]); etr.append(float(y.loc[oo + s] - pth[s - 1]))
            corr = (M.c3_correction(np.array(Xtr), np.array(etr), feats_now)
                    if len(etr) >= settings()["models"]["C3"]["min_training_errors"]
                    else np.zeros(M.H))
            vol[("C3", side)] = vol[("B2", side)] + corr
            b2hist[side][T] = (vol[("B2", side)], feats_now)
        for tgt, col in M.TARGETS.items():
            side = SIDE[tgt]
            fc = {"BENCH": M.bench(o, tgt, start), "B1": b1p[col].to_numpy()}
            for mdl in ("B2", "B3", "C3"):
                fc[mdl] = M.ecm_target(vol[(mdl, side)], tgt, b1p)
            for k in ("D1", "D2", "D3"):
                fc[k] = M.dlin(o, tgt, k, start)
            for mdl, path in fc.items():
                for s in range(1, M.H + 1):
                    rows.append((str(T), window, tgt, mdl, s, str(T + s), float(path[s - 1])))
        if verbose:
            print(T, flush=True)
    df = pd.DataFrame(rows, columns=["origin", "window", "target", "model", "step",
                                     "period", "log_forecast"])
    df.attrs["b3_fallbacks"] = b3_fallbacks
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / f"{window}.csv", index=False, float_format="%.10g")
    (OUT / f"{window}.meta.toml").write_text(f"b3_fallbacks = {b3_fallbacks}\n")
    return df
