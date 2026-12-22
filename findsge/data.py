"""Data and data-based calibration for the Finland DSGE (docs: findsge/README.md).

Reuses the trade model's data layer (dsge/data.py: pinned series cut at the origin's
information set) and adds two series: Finland's nominal effective exchange rate, so
foreign prices can be measured in the trading partners' own currencies, and hours worked.
Shares, import contents and the labour share are computed inside the estimation window.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import datalayer  # noqa: E402
from dsge import data as DD  # noqa: E402
from forecasting.competition import data as CD  # noqa: E402

FOREIGN = ["ystar", "pcx_f", "pmx_f", "pe_f", "s", "i"]
DOMESTIC = ["x", "m", "px", "pm", "c", "inv", "g", "y", "pc", "w", "n"]
OBS = FOREIGN + DOMESTIC
START = DD.START
PANDEMIC = DD.PANDEMIC
FINAL_USES = {"c": ["P3_S14", "P3_S15"], "g": ["P3_S13"], "inv": ["P51G"], "x": ["P6"]}


def neer_at(T: pd.Period) -> pd.Series:
    """Quarterly log nominal effective rate (BIS broad basket), up = WEAKER euro for
    Finland, complete quarters published by origin T (release lag of the BIS file)."""
    full = CD.full_data()
    s = np.log(CD._monthly(datalayer.load("FI_BIS_EER_M"), EER_TYPE="N", EER_BASKET="B"))
    s = s[s.index <= CD.cutoff(T) - 1 - full.lags["reer"]]
    return -CD._quarterly_mean(s)


def levels_at(T: pd.Period) -> pd.DataFrame:
    """Log levels of all observables published by origin T's cut-off (i: quarterly rate).
    Foreign prices in partners' currencies: USD price - log(USD per EUR) - s."""
    T = pd.Period(T, freq="Q")
    lv = DD.levels_at(T)
    out = pd.DataFrame(index=lv.index)
    s = neer_at(T).reindex(lv.index)
    out["ystar"] = lv["ystar"]
    for k in ("pcx", "pmx", "pe"):
        out[f"{k}_f"] = lv[f"{k}_usd"] - lv["e"] - s
    out["s"], out["i"] = s, lv["i"]
    for v in ("x", "m", "px", "pm", "c", "inv", "g", "y", "pc"):
        out[v] = lv[v]
    d1 = DD._eurostat_q("FI_EUROSTAT_NAQ_GDP_Q", na_item="D1", unit="CP_MEUR")
    hrs = {k: DD._eurostat_q("FI_EUROSTAT_NAQ_EMP_Q", na_item=k, unit="THS_HW", nace_r2="TOTAL")
           for k in ("SAL_DC", "EMP_DC")}
    out["w"] = np.log(d1 / hrs["SAL_DC"]).reindex(out.index)      # pay per hour of employees
    out["n"] = np.log(hrs["EMP_DC"]).reindex(out.index)           # hours of all employed
    return out.loc[:T, OBS]


def leontief_content(Ad: np.ndarray, am: np.ndarray, dom_use: np.ndarray, imp_use: float) -> float:
    """Import share of a final use that buys domestic products dom_use and imports imp_use
    directly, when a unit of industry output needs domestic inputs Ad (column) and
    imported inputs am: imports embodied in domestic products are am (I - Ad)^-1 dom_use."""
    embodied = am @ np.linalg.solve(np.eye(len(am)) - Ad, dom_use)
    return float((embodied + imp_use) / (dom_use.sum() + imp_use))


def import_content(year: str) -> dict:
    """Total (direct plus embodied) import content of each final use, basic prices, from
    the industry-by-industry input-output tables (all products; imported products)."""
    tot, imp = (datalayer.load(f"FI_NAIO_IOT_IXI_{k}_A") for k in ("TOTAL", "IMP"))
    t, m = (d[d.period == year].pivot_table(index="ind_ava", columns="ind_use", values="value",
                                            aggfunc="last") for d in (tot, imp))
    inds = [c for c in DD.industries(t.columns) if c in t.index and t.loc["P1", c] > 0]
    uses = sorted({u for v in FINAL_USES.values() for u in v})
    m = m.reindex(index=inds, columns=inds + uses).fillna(0.0)
    dom = t.reindex(index=inds, columns=inds + uses).fillna(0.0) - m
    X = t.loc["P1", inds].to_numpy(float)
    Ad, am = dom[inds].to_numpy() / X, m[inds].to_numpy().sum(axis=0) / X
    return {k: leontief_content(Ad, am, dom[u].sum(axis=1).to_numpy(), float(m[u].to_numpy().sum()))
            for k, u in FINAL_USES.items()}


def io_year(T: pd.Period) -> str:
    """Latest input-output year published by T (three-year lag); before the first table
    is published, the first table is used (flagged in the README)."""
    years = sorted(datalayer.load("FI_NAIO_IOT_IXI_TOTAL_A")["period"].astype(int).unique())
    ok = [y for y in years if y + CD.IO_PUBLICATION_LAG <= T.year]
    return str(ok[-1] if ok else years[0])


def calibration(T: pd.Period, start: pd.Period) -> dict:
    sh = DD.shares(T, start)
    sy = sh["c"] + sh["inv"] + sh["g"] + sh["x"] - sh["m"]
    sh = {k: v / sy for k, v in sh.items()}          # inventories excluded: shares sum to one
    yr = io_year(T)
    mu = import_content(yr)
    # one factor makes the import contents add up to the import share of GDP
    adj = sh["m"] / sum(sh[k] * mu[k] for k in mu)
    d1 = DD._eurostat_q("FI_EUROSTAT_NAQ_GDP_Q", na_item="D1", unit="CP_MEUR")
    b1g = DD._eurostat_q("FI_EUROSTAT_NAQ_GDP_Q", na_item="B1G", unit="CP_MEUR")
    sal, emp = (DD._eurostat_q("FI_EUROSTAT_NAQ_EMP_Q", na_item=k, unit="THS_PER", nace_r2="TOTAL")
                for k in ("SAL_DC", "EMP_DC"))
    ls = float((d1 * emp / sal / b1g).loc[start:T].mean())   # self-employed at the average wage
    return {"shares": sh, "mu": {k: v * adj for k, v in mu.items()}, "mu_raw": mu, "mu_adj": adj,
            "alpha": 1.0 - ls, "io_year": int(yr)}


@dataclass
class Dataset:
    T: pd.Period
    levels: pd.DataFrame
    obs: pd.DataFrame         # log differences (i in levels), minus in-window means
    means: pd.Series
    calib: dict


def dataset(T, start: pd.Period = START) -> Dataset:
    T = pd.Period(T, freq="Q")
    lv = levels_at(T).loc[start:T]
    ob = lv.diff()
    ob["i"] = lv["i"]
    ob = ob.iloc[1:]
    for p in PANDEMIC:            # domestic observables missing in the pandemic quarters
        if p in ob.index:
            ob.loc[p, DOMESTIC] = np.nan
    means = ob.mean()
    return Dataset(T=T, levels=lv, obs=ob - means, means=means, calib=calibration(T, start))
