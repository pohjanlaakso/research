"""Data and data-based calibration for the trade DSGE (docs: dsge/README.md).

Everything comes from pinned series through `datalayer.load`, cut at the forecast origin
T with the competition data layer (forecasting/competition/data.py: release lags and
publication lags of the input-output tables), so the model sees what the BVAR saw.
Calibrated shares are computed inside the estimation window only (no leakage rule,
Tatu 2026-12-11).
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import datalayer  # noqa: E402
from forecasting.competition import data as CD  # noqa: E402
from forecasting.competition import round3 as R3  # noqa: E402

FOREIGN = ["ystar", "pcx_usd", "pmx_usd", "pe_usd", "e", "i"]
DOMESTIC = ["x", "m", "px", "pm", "c", "inv", "g", "y", "pc", "w"]
OBS = FOREIGN + DOMESTIC
# variables observed as quarterly log differences; "i" is observed as a level
DIFFED = [v for v in OBS if v != "i"]
START = pd.Period("2000Q1", freq="Q")      # CPB data start, as B1-CPB-L2
PANDEMIC = [pd.Period(q, freq="Q") for q in ("2020Q2", "2020Q3", "2020Q4")]
TRADABLE = ("A", "B", "C")                 # NACE sections treated as the tradable sector
FINAL_USES = {"c": ["P3_S14", "P3_S15"], "g": ["P3_S13"], "inv": ["P51G"], "x": ["P6"]}


def _qna(sid: str, item: str, code: str) -> pd.Series:
    d = datalayer.load(sid)
    d = d[(d["taloustoimi_1_20180101"] == item) & (d["contentscode"] == code)]
    return pd.Series(d["value"].to_numpy(float),
                     index=pd.PeriodIndex(d["period"], freq="Q")).sort_index()


def _eurostat_q(sid: str, **sel) -> pd.Series:
    d = datalayer.load(sid)
    for k, v in sel.items():
        d = d[d[k] == v]
    idx = pd.PeriodIndex([str(p).replace("-", "") for p in d["period"]], freq="Q")
    return pd.Series(d["value"].to_numpy(float), index=idx).sort_index()


@dataclass
class Dataset:
    T: pd.Period
    levels: pd.DataFrame      # log levels (i: quarterly decimal rate), START..T
    obs: pd.DataFrame         # observables: log differences (and i), demeaned in-window
    means: pd.Series          # in-window means removed from obs (drifts)
    calib: dict               # data-based calibration


def levels_at(T: pd.Period) -> pd.DataFrame:
    """Log levels of all observables published by origin T's cut-off."""
    T = pd.Period(T, freq="Q")
    full = CD.full_data()
    # the competition layer's own series, cut at T's information set; unlike
    # R3.variables, no fill_edge: quarters not yet published stay NaN and the Kalman
    # filter treats them as missing
    q = CD.at_origin(full, T).q
    exr = R3._eurusd_quarterly(T).reindex(q.index)
    out = pd.DataFrame(index=q.index)
    out["ystar"] = R3._cpb_quarterly(full, T, "mv").reindex(q.index) - np.log(100.0)
    out["e"] = exr
    out["pcx_usd"] = R3._cpb_quarterly(full, T, "xp").reindex(q.index)
    out["pmx_usd"] = R3._cpb_quarterly(full, T, "mp").reindex(q.index)
    out["pe_usd"] = R3._usd_quarterly(full, T, "energy_usd").reindex(q.index)
    rate = _eurostat_q("RATES_EUROSTAT_3M_Q", geo="EA")
    out["i"] = (rate / 400.0).reindex(out.index)
    out["x"], out["m"], out["px"], out["pm"] = q["x_vol"], q["m_vol"], q["x_p"], q["m_p"]
    cv = _qna("FI_QNA_DEMAND_Q", "P3KS14_S15", "kausitvv2015")
    cn = _qna("FI_QNA_DEMAND_Q", "P3KS14_S15", "kausitcp")
    out["c"] = np.log(cv).reindex(out.index)
    out["pc"] = np.log(cn / cv).reindex(out.index)
    out["inv"] = np.log(_qna("FI_QNA_DEMAND_Q", "P51K", "kausitvv2015")).reindex(out.index)
    out["g"] = np.log(_qna("FI_QNA_DEMAND_Q", "P3KS13", "kausitvv2015")).reindex(out.index)
    out["y"] = np.log(_qna("FI_QNA_DEMAND_Q", "B1GMH", "kausitvv2015")).reindex(out.index)
    d1 = _eurostat_q("FI_EUROSTAT_NAQ_GDP_Q", na_item="D1", unit="CP_MEUR")
    sal = _eurostat_q("FI_EUROSTAT_NAQ_EMP_Q", na_item="SAL_DC", unit="THS_PER", nace_r2="TOTAL")
    out["w"] = np.log(d1 / sal).reindex(out.index)
    # nothing after T (quarterly national accounts end at T in the competition layer)
    return out.loc[:T, OBS]


def shares(T: pd.Period, start: pd.Period = START) -> dict:
    """Nominal expenditure shares of GDP, in-window means (current prices)."""
    win = slice(start, T)
    gdp = _qna("FI_QNA_DEMAND_Q", "B1GMH", "kausitcp").loc[win]
    comp = {"c": _qna("FI_QNA_DEMAND_Q", "P3KS14_S15", "kausitcp"),
            "inv": _qna("FI_QNA_DEMAND_Q", "P51K", "kausitcp"),
            "g": _qna("FI_QNA_DEMAND_Q", "P3KS13", "kausitcp"),
            "x": _qna("FI_QNA_EXP_Q", "P6K", "kausitcp"),
            "m": _qna("FI_QNA_IMP_Q", "P7R", "kausitcp")}
    return {k: float((v.loc[win] / gdp).mean()) for k, v in comp.items()}


def io_calibration(T: pd.Period) -> dict:
    """Import intensities from the latest Eurostat use table for imports published by T
    (IO_PUBLICATION_LAG of the competition layer)."""
    T = pd.Period(T, freq="Q")
    imp = datalayer.load("FI_NAIO_USE_BP_IMP_A")
    tot = datalayer.load("FI_NAIO_USE_BP_TOTAL_A")
    years = sorted(int(y) for y in imp["period"].unique() if int(y) + CD.IO_PUBLICATION_LAG <= T.year)
    if not years:
        raise ValueError(f"no input-output table published by {T}")
    yr = str(years[-1])
    a = imp[(imp.period == yr) & (imp.prd_ava == "CPA_TOTAL")].set_index("ind_use")["value"]
    p1 = tot[(tot.period == yr) & (tot.prd_ava == "P1")].set_index("ind_use")["value"]
    inds = industries(a.index)
    trad = [c for c in inds if c[0] in TRADABLE]
    nont = [c for c in inds if c[0] not in TRADABLE]
    imp_int = {g: float(a.reindex(cs).fillna(0).sum()) for g, cs in (("T", trad), ("N", nont))}
    out_ind = {g: float(p1.reindex(cs).fillna(0).sum()) for g, cs in (("T", trad), ("N", nont))}
    imp_fin = {k: float(a.reindex(v).fillna(0).sum()) for k, v in FINAL_USES.items()}
    total_imp = float(a["TU"])                 # total use of imports: industries + final uses
    # exports of tradable products (CPA A, B, C) relative to tradable output
    exp = tot[(tot.period == yr) & (tot.ind_use == "P6")].set_index("prd_ava")["value"]
    exp_t = float(sum(v for k, v in exp.items() if k.startswith("CPA_") and k[4:5] in TRADABLE))
    use_c = tot[(tot.period == yr) & (tot.prd_ava == "CPA_TOTAL")].set_index("ind_use")["value"]
    cons_tot = float(use_c.reindex(FINAL_USES["c"]).sum())
    return {
        "io_year": int(yr),
        "lambda": sum(imp_int.values()) / total_imp,            # intermediate share of imports
        "sT": imp_int["T"] / sum(imp_int.values()),             # tradables' share of intermediate imports
        "alpha_m": imp_int["T"] / out_ind["T"],                 # imported inputs / tradable output
        "alpha_N": imp_int["N"] / out_ind["N"],                 # imported inputs / non-tradable output
        "sX": exp_t / out_ind["T"],                             # exports / tradable output
        "omega_c": imp_fin["c"] / cons_tot,                     # direct import share of consumption
        "w_fin": {k: v / sum(imp_fin.values()) for k, v in imp_fin.items()},  # final-import weights
    }


def industries(codes) -> list[str]:
    """NACE industry columns of a Eurostat use table: a section letter alone (O, P, T, U)
    or a letter followed by digits (C10-12, M69_70); final-use codes (P3, P51G, P6 ...)
    and totals (TOTAL, TU, TFU) excluded. Note P alone is education."""
    return [c for c in codes if (len(c) == 1 and c.isalpha())
            or (re.match(r"^[A-Z]\d", c) and not c.startswith("P"))]


def dataset(T: pd.Period, start: pd.Period = START) -> Dataset:
    T = pd.Period(T, freq="Q")
    lv = levels_at(T).loc[start:T]
    ob = pd.DataFrame(index=lv.index)
    for v in OBS:
        ob[v] = lv[v].diff() if v in DIFFED else lv[v]
    ob = ob.iloc[1:]
    for p in PANDEMIC:            # pandemic quarters: domestic observables treated as missing
        if p in ob.index:
            ob.loc[p, DOMESTIC] = np.nan
    means = ob.mean()
    obs = ob - means
    # real rate for the discount factor: in-window mean of i minus mean consumption inflation
    rbar = float(lv["i"].mean() - lv["pc"].diff().mean())
    calib = {"shares": shares(T, start), **io_calibration(T), "rbar": rbar,
             "beta": 1.0 / (1.0 + max(rbar, 0.0))}
    return Dataset(T=T, levels=lv, obs=obs, means=means, calib=calib)
