"""Uses of the estimated Finland DSGE: forecasts with bands, scenarios, variance shares.
Scenario engine and impulse responses are those of the trade model (dsge/analysis.py)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.special import ndtr

from dsge.kalman import kfilter
from findsge import model as Mo

FOREIGN_LEVELS = ["ystar", "pcx_f", "pmx_f", "pe_f", "s", "i"]
TARGETS = {"FI_EXP_VOL_SA": "x", "FI_IMP_VOL_SA": "m", "FI_EXP_PRICE_SA": "px", "FI_IMP_PRICE_SA": "pm"}
SCENARIO_LENGTH = 60           # quarters
LOG_PERCENT = "percent (100 x log deviation)"       # units of scenario results
Z10 = 1.2815515655446004      # 90th percentile of the standard normal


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


def filtered_state(ss: Mo.StateSpace, Y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Mean and covariance of the state in the last row of Y given all of Y."""
    f = kfilter(ss.T, ss.R, ss.Q, ss.Z, ss.H, Y[:-1], ss.P0)
    a, P = f.a_next, f.P_next
    ix = np.flatnonzero(~np.isnan(Y[-1]))
    if ix.size == 0:
        return a, P
    Z = ss.Z[ix]
    K = P @ Z.T @ np.linalg.inv(Z @ P @ Z.T)
    P = P - K @ Z @ P
    return a + K @ (Y[-1, ix] - Z @ a), (P + P.T) / 2


def forecast_moments(ss: Mo.StateSpace, post, H: int, targets) -> np.ndarray:
    """Mean and standard deviation of the observed log level of each target 1..H quarters
    after the origin, given the parameters: (targets, H, 2). Last observed level + drift +
    model change; the spread is that of the model's shocks and of the unknown state."""
    a, P = filtered_state(ss, post.Y)
    RQR = ss.R @ ss.Q @ ss.R.T
    ix = {v: k for k, v in enumerate(ss.names)}
    out = np.zeros((len(targets), H, 2))
    for k, v in enumerate(targets):
        z = np.zeros(len(ss.names))
        z[ix[v]] = 1.0
        extra = "zd" if v == "y" else f"v_{v}"      # what the published level adds to v
        if extra in ix:
            z[ix[extra]] = 1.0
        last = post.ds.levels[v].iloc[-1]
        if np.isnan(last):
            raise ValueError(f"{v} is not observed at the origin")
        zh, shock_var = z.copy(), 0.0
        for h in range(1, H + 1):
            shock_var += zh @ RQR @ zh
            zh = zh @ ss.T
            d = zh - z
            out[k, h - 1] = last + h * post.ds.means[v] + d @ a, np.sqrt(d @ P @ d + shock_var)
    return out


def mixture_quantile(mean: np.ndarray, sd: np.ndarray, q: float) -> np.ndarray:
    """Quantile q of an equal-weight mixture of normals over axis 0, by bisection."""
    lo, hi = (mean - 10 * sd).min(axis=0), (mean + 10 * sd).max(axis=0)
    for _ in range(80):
        mid = (lo + hi) / 2
        below = ndtr((mid - mean) / sd).mean(axis=0) < q
        lo, hi = np.where(below, mid, lo), np.where(below, hi, mid)
    return (lo + hi) / 2


def forecast(systems, post, H: int, targets=("x", "m", "px", "pm", "y")) -> pd.DataFrame:
    """Median, 10th and 90th percentile of the observed log level of each target 1..H
    quarters after the origin. `systems`: one state space, or one per parameter draw; with
    draws the bands include uncertainty about the parameters in Mo.PARAMS, but not about the
    trend growth rates and the foreign block, which are held at their estimates."""
    systems = [systems] if isinstance(systems, Mo.StateSpace) else systems
    M = np.array([forecast_moments(ss, post, H, targets) for ss in systems])
    q = {k: mixture_quantile(M[..., 0], M[..., 1], v) for k, v in
         (("log_forecast", 0.5), ("q10", 0.1), ("q90", 0.9))}
    return pd.DataFrame([(v, h + 1, *(q[c][k, h] for c in q)) for k, v in enumerate(targets) for h in range(H)],
                        columns=["var", "step", *q])


def foreign_scenario(name: str, desc: str, H: int, **paths) -> Scenario:
    """The named foreign variables follow the given paths; the other foreign variables
    stay at baseline."""
    full = {v: np.zeros(H) for v in FOREIGN_LEVELS}
    for k, v in paths.items():
        if k not in full:
            raise KeyError(k)
        full[k] = np.asarray(v, float)
    return Scenario(name, desc, full, Mo.FOREIGN_SHOCKS)


def scenarios(slope: float, H: int = SCENARIO_LENGTH) -> dict:
    """name -> function(state space, shares) returning deviations from baseline.
    slope: how much Finland's effective rate moves when the euro's own moves one percent."""
    one = np.ones(H)

    def foreign(**p):
        return lambda ss, sh: run_scenario(ss, foreign_scenario("s", "", H, **p), H)

    def shock(e, var, size, share=None):      # one shock sized by its first-quarter effect on var
        def f(ss, sh):
            d = irf(ss, e, 1.0, H)
            return d * (size / (d[var].iloc[0] * (sh[share] if share else 1.0)))
        return f
    return {
        "demand_minus1": foreign(ystar=np.log(0.99) * one),
        "euro_minus10": foreign(s=slope * np.log(1 / 0.9) * one),
        "ecb_plus100bp": foreign(i=0.0025 * 0.8 ** np.arange(H)),
        "energy_plus20": foreign(pe_f=np.log(1.2) * np.r_[np.ones(4), np.zeros(H - 4)]),
        "export_share_minus5": shock("e_x", "x", np.log(0.95)),
        "government_plus1gdp": shock("e_g", "g", 0.01, "g"),
    }


def variance_shares(ss: Mo.StateSpace, var: str, H: int) -> pd.Series:
    """Shares of the H-quarter-ahead forecast-error variance of a model variable by
    group of shocks. Foreign shocks are one group (their ordering has no meaning)."""
    z = np.zeros(len(ss.names))
    z[ss.names.index(var)] = 1.0
    total = np.zeros(len(ss.shocks))
    for _ in range(H):
        total += (z @ ss.R) ** 2 * np.diag(ss.Q)
        z = z @ ss.T
    s = pd.Series(total / total.sum(), index=ss.shocks)
    groups = {"foreign": Mo.FOREIGN_SHOCKS, "demand": ["e_c", "e_i", "e_g"], "productivity": ["e_a"],
              "prices_wages": ["e_p", "e_w"], "export_share": ["e_x"], "import_preference": ["e_m"],
              "trade_prices": ["e_px", "e_pm"]}
    return pd.Series({g: s[k].sum() for g, k in groups.items()})

