"""Uses of the estimated trade DSGE: impulse responses, variance decompositions,
scenarios as deviations from a baseline, and the cross-check against the BVAR baseline.

All functions work on one parameter vector; the report script loops over posterior
draws for bands. Variables are log deviations (x 100 = percent), i in quarterly decimals.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from dsge import model as Mo
from dsge.kalman import smooth

REPORT_VARS = ["x", "m", "px", "pm", "tot", "y", "nx"]
FOREIGN_LEVELS = ["ystar", "pcx_usd", "pmx_usd", "pe_usd", "e", "i"]


def ss_for(theta, post) -> Mo.StateSpace:
    return Mo.state_space(Mo.unpack(theta), post.ds.calib, post.fv, post.obs_names)


def simulate(ss: Mo.StateSpace, shocks: np.ndarray, s0: np.ndarray | None = None) -> np.ndarray:
    """States for shock paths (H x n_shocks) from s0 (default zero)."""
    s = np.zeros(ss.T.shape[0]) if s0 is None else s0.copy()
    out = []
    for e in shocks:
        s = ss.T @ s + ss.R @ e
        out.append(s.copy())
    return np.array(out)


def irf(ss: Mo.StateSpace, shock: str, size: float, H: int) -> pd.DataFrame:
    e = np.zeros((H, len(ss.shocks)))
    e[0, ss.shocks.index(shock)] = size
    return pd.DataFrame(simulate(ss, e), columns=ss.names)


def fevd(ss: Mo.StateSpace, var: str, H: int) -> pd.Series:
    """Share of the H-step forecast-error variance of `var` due to each shock (foreign
    shocks grouped, since their Cholesky ordering has no economic meaning)."""
    k = ss.names.index(var)
    sd = np.sqrt(np.diag(ss.Q))
    contrib = np.zeros(len(ss.shocks))
    Th = np.eye(ss.T.shape[0])
    for _ in range(H):
        contrib += (Th @ ss.R)[k] ** 2 * sd ** 2
        Th = ss.T @ Th
    s = pd.Series(contrib / contrib.sum(), index=ss.shocks)
    out = s.drop(Mo.FOREIGN_SHOCKS)
    out["foreign (all six)"] = s[Mo.FOREIGN_SHOCKS].sum()
    return out


@dataclass
class Scenario:
    name: str
    description: str
    paths: dict          # variable -> deviation path (length <= H), held by `by` shocks
    by: list             # shocks that move to hold the paths


def run_scenario(ss: Mo.StateSpace, sc: Scenario, H: int) -> pd.DataFrame:
    """Deviation from baseline when the listed variables follow the given deviation paths
    (zero after the path ends unless the path is as long as H) and every other shock is
    zero. Each quarter the `by` shocks are set so the paths hold exactly (unanticipated
    each quarter, as in conditional forecasting). With fewer held variables than `by`
    shocks, the minimum-norm shocks are used: for the unit-variance foreign innovations
    these are the most likely shocks, so the other foreign variables move as they
    typically do with the held one."""
    held = list(sc.paths)
    rows = [ss.names.index(v) for v in held]
    cols = [ss.shocks.index(s) for s in sc.by]
    if len(rows) > len(cols):
        raise ValueError("need at least as many shocks as held variables")
    target = np.zeros((H, len(held)))
    for j, v in enumerate(held):
        p = np.asarray(sc.paths[v], float)
        target[: len(p), j] = p
    s = np.zeros(ss.T.shape[0])
    out = []
    Rsub = ss.R[np.ix_(rows, cols)]
    for h in range(H):
        pred = ss.T @ s
        e = np.zeros(len(ss.shocks))
        e[cols] = np.linalg.pinv(Rsub) @ (target[h] - pred[rows])
        s = pred + ss.R @ e
        if not np.allclose(s[rows], target[h], atol=1e-10):
            raise ValueError("the `by` shocks cannot hold the scenario paths exactly")
        out.append(s.copy())
    return pd.DataFrame(out, columns=ss.names)


def horizon_table(dev: pd.DataFrame, vars_=REPORT_VARS) -> pd.DataFrame:
    """Deviation (percent; nx in percent of GDP) at: next quarter, average of quarters 1-4,
    average of quarters 5-8, the last quarter, and the sum over all quarters."""
    d = dev[vars_] * 100
    return pd.DataFrame({"next_quarter": d.iloc[0], "first_year": d.iloc[:4].mean(),
                         "second_year": d.iloc[4:8].mean(), "end": d.iloc[-1],
                         "cumulative": d.sum()})


# ---------------------------------------------------------------- BVAR cross-check

BVAR_MAP = {"FI_EXP_VOL_SA": "x", "FI_IMP_VOL_SA": "m", "FI_EXP_PRICE_SA": "px",
            "FI_IMP_PRICE_SA": "pm"}


def bvar_obs(post, bvar_levels: pd.DataFrame) -> pd.DataFrame:
    """BVAR log-level paths (columns x, m, px, pm; future quarters) as DSGE observables:
    log differences from the last observed quarter, minus the in-window drift."""
    last = post.ds.levels.iloc[-1]
    lv = pd.concat([last[list(bvar_levels.columns)].to_frame().T, bvar_levels])
    d = lv.diff().iloc[1:]
    return d - post.ds.means[list(bvar_levels.columns)]


def condition(ss: Mo.StateSpace, post, future_obs: pd.DataFrame, sample_cols=None):
    """Kalman smoother over the sample plus the future quarters, where only the columns of
    `future_obs` are observed. With `sample_cols`, only those columns are observed in the
    sample too (a like-for-like in-sample comparison). Returns smoothed states and shocks."""
    fut = pd.DataFrame(np.nan, index=future_obs.index, columns=post.obs_names)
    for c in future_obs.columns:
        fut[c] = future_obs[c]
    Ys = post.Y.copy()
    if sample_cols is not None:
        keep = [post.obs_names.index(c) for c in sample_cols]
        Ys[:, [j for j in range(Ys.shape[1]) if j not in keep]] = np.nan
    Y = np.vstack([Ys, fut.to_numpy()])
    st, sh = smooth(ss.T, ss.R, ss.Q, ss.Z, ss.H, Y, ss.P0)
    idx = list(post.ds.obs.index) + list(future_obs.index)
    return (pd.DataFrame(st, index=idx, columns=ss.names),
            pd.DataFrame(sh, index=idx, columns=ss.shocks))


def standardised(ss: Mo.StateSpace, shocks: pd.DataFrame) -> pd.DataFrame:
    return shocks / np.sqrt(np.diag(ss.Q))


def unconditional_forecast(ss: Mo.StateSpace, post, H: int) -> pd.DataFrame:
    """Mean forecast from the smoothed end-of-sample state (shocks zero after T). Row 0 is
    the end-of-sample state and rows 1..H the forecast, the layout to_levels expects."""
    st, _ = smooth(ss.T, ss.R, ss.Q, ss.Z, ss.H, post.Y, ss.P0)
    fc = simulate(ss, np.zeros((H, len(ss.shocks))), st[-1])
    return pd.DataFrame(np.vstack([st[-1], fc]), columns=ss.names)


def to_levels(post, dev_states: pd.DataFrame, var: str, H: int) -> np.ndarray:
    """Model forecast of an observed variable's log level: last observation + cumulated
    (model change + drift). dev_states hold the model's states for the H future quarters,
    preceded by the end-of-sample state in row 0."""
    d = np.diff(dev_states[var].to_numpy()) + post.ds.means[var]
    return post.ds.levels[var].iloc[-1] + np.cumsum(d)[:H]


def equilibrium_gaps(st: pd.DataFrame, p: dict, cal: dict) -> pd.DataFrame:
    """Distance of each trade variable from its long-run (error-correction) target, in
    log points: exports vs foreign demand and relative price; export and import prices
    vs their targets; imports vs their demand and relative-price drivers."""
    lam, sT, wf = cal["lambda"], cal["sT"], cal["w_fin"]
    x_eq = st["ystar"] - p["eta_x"] * (st["px"] - st["pcx"])
    mint_eq = sT * st["yT"] + (1 - sT) * st["d"] - p["sigma_m"] * (st["pm"] - st["pY"])
    mfin_eq = (wf["c"] * st["c"] + wf["g"] * st["g"] + wf["inv"] * st["inv"] + wf["x"] * st["x"]
               - p["sigma_m"] * (st["pm"] - st["pc"]))
    return pd.DataFrame({"x": st["x"] - x_eq, "px": st["px"] - st["pxs"],
                         "pm": st["pm"] - st["pms"], "m": st["m"] - (lam * mint_eq + (1 - lam) * mfin_eq)})
