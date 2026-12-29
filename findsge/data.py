"""Data and data-based calibration for the Finland DSGE (docs: findsge/README.md).

Reuses the trade model's data layer (dsge/data.py: pinned series cut at the origin's
information set) and adds two series: Finland's nominal effective exchange rate, so
foreign prices can be measured in the trading partners' own currencies, and hours worked.
Shares, import contents and the labour share are computed inside the estimation window.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import datalayer  # noqa: E402
from dsge import data as DD  # noqa: E402
from findsge.dataset import (DOMESTIC, FOREIGN, OBS, PANDEMIC, START, Dataset, close_accounts,  # noqa: E402,F401
                             leontief_content, make_dataset)
from forecasting.competition import data as CD  # noqa: E402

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
    """Latest input-output year published by T (three-year lag)."""
    years = sorted(datalayer.load("FI_NAIO_IOT_IXI_TOTAL_A")["period"].astype(int).unique())
    ok = [y for y in years if y + CD.IO_PUBLICATION_LAG <= T.year]
    if not ok:
        raise ValueError(f"no input-output table published by {T}")
    return str(ok[-1])


def fuel_share(year: str) -> float:
    """Refined petroleum products (CPA C19) as a share of household and NPISH consumption
    at basic prices (before taxes and trade margins), from the input-output use table."""
    d = datalayer.load("FI_NAIO_USE_BP_TOTAL_A")
    d = d[(d["period"] == year) & d["ind_use"].isin(FINAL_USES["c"])]
    return float(d[d["prd_ava"] == "CPA_C19"]["value"].sum() / d[d["prd_ava"] == "CPA_TOTAL"]["value"].sum())


def calibration(T: pd.Period, start: pd.Period) -> dict:
    yr = io_year(T)
    d1 = DD._eurostat_q("FI_EUROSTAT_NAQ_GDP_Q", na_item="D1", unit="CP_MEUR")
    b1g = DD._eurostat_q("FI_EUROSTAT_NAQ_GDP_Q", na_item="B1G", unit="CP_MEUR")
    sal, emp = (DD._eurostat_q("FI_EUROSTAT_NAQ_EMP_Q", na_item=k, unit="THS_PER", nace_r2="TOTAL")
                for k in ("SAL_DC", "EMP_DC"))
    ls = float((d1 * emp / sal / b1g).loc[start:T].mean())   # self-employed at the average wage
    return close_accounts(DD.shares(T, start), import_content(yr), fuel_share(yr), ls, int(yr))


def dataset(T, start: pd.Period = START) -> Dataset:
    T = pd.Period(T, freq="Q")
    return make_dataset(levels_at(T), calibration(T, start), T, start)


def euro_to_finland(T: pd.Period) -> float:
    """Percent change in Finland's nominal effective rate when the euro's own effective
    rate changes one percent: OLS slope of quarterly log changes, 2000Q1 to T. Finland's
    basket holds euro-area partners, whose currency does not move against it."""
    def q(sid, area):
        d = datalayer.load(sid)
        d = d[d["REF_AREA"] == area]
        return CD._quarterly_mean(np.log(CD._monthly(d, EER_TYPE="N", EER_BASKET="B"))).loc[START:T].diff().dropna()
    fi, ea = q("FI_BIS_EER_M", "FI"), q("PARTNERS_BIS_EER_M", "XM")
    ea, fi = ea - ea.mean(), fi - fi.mean()
    return float((ea * fi).sum() / (ea ** 2).sum())
