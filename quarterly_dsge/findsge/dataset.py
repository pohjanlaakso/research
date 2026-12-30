"""What the model needs to know about data, without reading any: variable names, sample
rules, and the step from log levels and a calibration to a demeaned estimation sample.
Pure (numpy and pandas only), so the self-contained folder quarterly_dsge/ carries a copy."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

FOREIGN = ["ystar", "pcx_f", "pmx_f", "pe_f", "s", "i"]
DOMESTIC = ["x", "m", "px", "pm", "c", "inv", "g", "y", "pc", "w", "n"]
OBS = FOREIGN + DOMESTIC
START = pd.Period("2000Q1", freq="Q")      # CPB data start
PANDEMIC = [pd.Period(q, freq="Q") for q in ("2020Q2", "2020Q3", "2020Q4")]


@dataclass
class Dataset:
    T: pd.Period
    levels: pd.DataFrame
    obs: pd.DataFrame         # log differences (i in levels), minus in-window means
    means: pd.Series
    calib: dict


def make_dataset(levels: pd.DataFrame, calib: dict, T, start: pd.Period = START) -> Dataset:
    T = pd.Period(T, freq="Q")
    lv = levels.loc[start:T, OBS]
    ob = lv.diff()
    ob["i"] = lv["i"]
    ob = ob.iloc[1:]
    for p in PANDEMIC:            # domestic observables missing in the pandemic quarters
        if p in ob.index:
            ob.loc[p, DOMESTIC] = np.nan
    means = ob.mean()
    return Dataset(T=T, levels=lv, obs=ob - means, means=means, calib=calib)


def leontief_content(Ad: np.ndarray, am: np.ndarray, dom_use: np.ndarray, imp_use: float) -> float:
    """Import share of a final use that buys domestic products dom_use and imports imp_use
    directly, when a unit of industry output needs domestic inputs Ad (column) and
    imported inputs am: imports embodied in domestic products are am (I - Ad)^-1 dom_use."""
    embodied = am @ np.linalg.solve(np.eye(len(am)) - Ad, dom_use)
    return float((embodied + imp_use) / (dom_use.sum() + imp_use))


def close_accounts(nominal: dict, content: dict, fuel_share: float, labour_share: float, io_year: int) -> dict:
    """The calibration from its raw ingredients: nominal shares of GDP (c, inv, g, x, m),
    import content of each use, the share of refined fuels in household consumption, the
    labour share. Inventories are left out, so the expenditure shares sum to one, and one
    factor makes the import contents add up to the import share of GDP."""
    sy = nominal["c"] + nominal["inv"] + nominal["g"] + nominal["x"] - nominal["m"]
    sh = {k: v / sy for k, v in nominal.items()}
    adj = sh["m"] / sum(sh[k] * content[k] for k in content)
    mu = {k: v * adj for k, v in content.items()}
    if not 0 <= fuel_share < mu["c"]:
        raise ValueError(f"fuel share of consumption {fuel_share} is not below its import content {mu['c']}")
    return {"shares": sh, "mu": mu, "mu_raw": content, "mu_adj": adj, "w_e": fuel_share,
            "alpha": 1.0 - labour_share, "io_year": int(io_year)}
