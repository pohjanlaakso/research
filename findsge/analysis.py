"""Uses of the estimated Finland DSGE: forecasts with bands, scenarios, variance shares.
Scenario engine and impulse responses are the trade model's (dsge/analysis.py), which
work on any state-space object of this form."""
from __future__ import annotations

import numpy as np
import pandas as pd

from dsge.analysis import Scenario, irf, run_scenario
from dsge.kalman import kfilter
from findsge import model as Mo

FOREIGN_LEVELS = ["ystar", "pcx_f", "pmx_f", "pe_f", "s", "i"]
TARGETS = {"FI_EXP_VOL_SA": "x", "FI_IMP_VOL_SA": "m", "FI_EXP_PRICE_SA": "px", "FI_IMP_PRICE_SA": "pm"}
Z10 = 1.2815515655446004      # 90th percentile of the standard normal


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


def forecast(ss: Mo.StateSpace, post, H: int, targets=("x", "m", "px", "pm", "y")) -> pd.DataFrame:
    """Forecast of the observed log level of each target 1..H quarters after the origin:
    last observed level + drift + model change, with 10th and 90th percentiles from the
    model's shocks and state uncertainty (parameters fixed)."""
    a, P = filtered_state(ss, post.Y)
    RQR = ss.R @ ss.Q @ ss.R.T
    ix = {v: k for k, v in enumerate(ss.names)}
    rows = []
    for v in targets:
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
            mean = last + h * post.ds.means[v] + d @ a
            sd = np.sqrt(d @ P @ d + shock_var)
            rows.append((v, h, mean, mean - Z10 * sd, mean + Z10 * sd))
    return pd.DataFrame(rows, columns=["var", "step", "log_forecast", "q10", "q90"])


def foreign_scenario(name: str, desc: str, H: int, **paths) -> Scenario:
    """The named foreign variables follow the given paths; the other foreign variables
    stay at baseline."""
    full = {v: np.zeros(H) for v in FOREIGN_LEVELS}
    for k, v in paths.items():
        if k not in full:
            raise KeyError(k)
        full[k] = np.asarray(v, float)
    return Scenario(name, desc, full, Mo.FOREIGN_SHOCKS)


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


__all__ = ["Scenario", "irf", "run_scenario", "forecast", "filtered_state", "foreign_scenario",
           "variance_shares", "FOREIGN_LEVELS", "TARGETS"]
