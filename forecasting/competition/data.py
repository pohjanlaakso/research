"""Data for the model competition (design v5, forecasting/competition/settings.toml).

`full_data()` loads every pinned input once. `at_origin(full, T)` returns only what was
published by origin T's data cut-off (the end of the second month after quarter T):
quarterly national accounts up to T, monthly series up to the cut-off minus their
release lag, annual weights only for periods published by then. Every model sees
nothing but `at_origin(...)` output, so leakage is controlled in one place (and tested
in tests/test_competition_leakage.py).

All quarterly series are returned as log levels (or log indices) in a DataFrame with a
quarterly PeriodIndex. Monthly series enter as quarterly means of complete quarters.
"""
from __future__ import annotations

import sys
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import datalayer  # noqa: E402

PARTNERS = ("DEU", "SWE", "USA", "NLD", "CHN", "NOR", "POL", "GBR")
ISO2 = {"DEU": "DE", "SWE": "SE", "USA": "US", "NLD": "NL", "CHN": "CN", "NOR": "NO",
        "POL": "PL", "GBR": "GB"}
CUTOFF_MONTHS = 2          # settings.toml [backtest] cutoff_months_after_quarter
IO_PUBLICATION_LAG = 3     # an input-output table for year y is used from year y + 3
BIS_PUBLICATION_LAG = 2    # BIS weights for period a_b are used from year b + 2


def _month(p: str) -> pd.Period:
    s = str(p).replace(" ", "").replace("M", "-")
    if len(s) == 6 and s.isdigit():
        s = s[:4] + "-" + s[4:]
    return pd.Period(s, freq="M")


def _monthly(df: pd.DataFrame, **sel) -> pd.Series:
    for k, v in sel.items():
        df = df[df[k] == v]
    s = pd.Series(df["value"].to_numpy(float), index=[_month(p) for p in df["period"]])
    return s.groupby(level=0).last().sort_index()


@dataclass
class Full:
    q: pd.DataFrame            # quarterly log series, full history
    m: pd.DataFrame            # monthly log series, full history
    lags: dict[str, int]       # release lag (months) per monthly column
    io: dict[int, dict]        # year -> import share per demand component
    bis: dict[int, dict]       # last year of weight period -> partner weights


def _vintage_month(sid: str) -> pd.Period:
    reg = tomllib.loads((ROOT / "data" / "series.toml").read_text())["series"]
    return pd.Period(reg[sid]["vintage"][:7], freq="M")


@lru_cache(maxsize=1)
def full_data() -> Full:
    # --- quarterly national accounts (published SA+WDA)
    def qna(sid, item, code):
        d = datalayer.load(sid)
        d = d[(d["taloustoimi_1_20180101"] == item) & (d["contentscode"] == code)]
        return pd.Series(d["value"].to_numpy(float),
                         index=pd.PeriodIndex(d["period"], freq="Q")).sort_index()

    q = pd.DataFrame({
        "x_vol": qna("FI_QNA_EXP_Q", "P6K", "kausitvv2015"),
        "x_val": qna("FI_QNA_EXP_Q", "P6K", "kausitcp"),
        "m_vol": qna("FI_QNA_IMP_Q", "P7R", "kausitvv2015"),
        "m_val": qna("FI_QNA_IMP_Q", "P7R", "kausitcp"),
        "c_priv": qna("FI_QNA_DEMAND_Q", "P3KS14_S15", "kausitvv2015"),
        "c_pub": qna("FI_QNA_DEMAND_Q", "P3KS13", "kausitvv2015"),
        "gfcf": qna("FI_QNA_DEMAND_Q", "P51K", "kausitvv2015"),
        "dd_vol": qna("FI_QNA_DEMAND_Q", "USEX", "kausitvv2015"),
        "dd_val": qna("FI_QNA_DEMAND_Q", "USEX", "kausitcp"),
    })
    q = np.log(q)
    q["x_p"] = q["x_val"] - q["x_vol"]
    q["m_p"] = q["m_val"] - q["m_vol"]
    q["dd_p"] = q["dd_val"] - q["dd_vol"]

    # --- monthly indicators
    m = {}
    tul_h = datalayer.load("FI_TULLI_SITC1_HIST_M")
    tul_n = datalayer.load("FI_TULLI_SITC1_M")
    for flow, name in (("2", "cust_x"), ("1", "cust_m")):
        h = _monthly(tul_h, **{"Classification of Products SITC1": "0-9", "Flow": flow})
        n = _monthly(tul_n, **{"Classification of Products SITC1": "0-9", "Flow": flow})
        s = pd.concat([h[h.index < n.index.min()], n])
        m[name] = s
    pr = datalayer.load("FI_PRICE_EXPIMP_M")
    m["price_x"] = _monthly(pr, thi_hinkasind_1_20180101="4")
    m["price_m"] = _monthly(pr, thi_hinkasind_1_20180101="5")
    cpb = datalayer.load("WORLD_CPB_WTM_M")
    m["world_trade"] = _monthly(cpb, code="tgz_w1_qnmi_sn")
    m["ea_imports"] = _monthly(cpb, code="mgz_e6_qnmi_sn")
    m["ip_fin"] = _monthly(datalayer.load("FIN_UNIDO_IIP_SA_M"), a="C")
    for c in PARTNERS:
        m[f"ip_{c.lower()}"] = _monthly(datalayer.load(f"{c}_UNIDO_IIP_SA_M"), a="C")
    eer = datalayer.load("FI_BIS_EER_M")
    m["reer"] = _monthly(eer, EER_TYPE="R", EER_BASKET="B")
    m = pd.DataFrame(m)
    m = np.log(m[m.index >= pd.Period("1990-01", freq="M")])

    vint = {"cust_x": "FI_TULLI_SITC1_M", "cust_m": "FI_TULLI_SITC1_M",
            "price_x": "FI_PRICE_EXPIMP_M", "price_m": "FI_PRICE_EXPIMP_M",
            "world_trade": "WORLD_CPB_WTM_M", "ea_imports": "WORLD_CPB_WTM_M",
            "ip_fin": "FIN_UNIDO_IIP_SA_M", "reer": "FI_BIS_EER_M",
            **{f"ip_{c.lower()}": f"{c}_UNIDO_IIP_SA_M" for c in PARTNERS}}
    lags = {}
    for col, sid in vint.items():
        last = m[col].dropna().index.max()
        lags[col] = max(0, (_vintage_month(sid) - last).n - 1)

    # --- input-output import shares (direct import content of each final use)
    imp = datalayer.load("FI_NAIO_USE_BP_IMP_A")
    tot = datalayer.load("FI_NAIO_USE_BP_TOTAL_A")
    io = {}
    uses = {"c_priv": ["P3_S14", "P3_S15"], "c_pub": ["P3_S13"], "gfcf": ["P51G"],
            "x_vol": ["P6"]}
    for y in sorted(imp["period"].unique()):
        a = imp[(imp.period == y) & (imp.prd_ava == "CPA_TOTAL")].set_index("ind_use")["value"]
        b = tot[(tot.period == y) & (tot.prd_ava == "CPA_TOTAL")].set_index("ind_use")["value"]
        io[int(y)] = {k: float(a.reindex(v).sum() / b.reindex(v).sum()) for k, v in uses.items()}

    # --- BIS broad trade weights of Finland's partners
    w = datalayer.load("BIS_EER_WEIGHTS_BROAD")
    w = w[w["eer_for"] == "FI"]
    bis = {}
    for per in w["period"].unique():
        end = int(str(per).split("_")[1])
        ww = w[w.period == per].set_index("weight_on")["value"]
        v = {c: float(ww.get(ISO2[c], 0.0)) for c in PARTNERS}
        tot_w = sum(v.values())
        bis[end] = {c: x / tot_w for c, x in v.items()}
    return Full(q=q, m=m, lags=lags, io=io, bis=bis)


def cutoff(T: pd.Period) -> pd.Period:
    """Last calendar month of origin T's information set (month in which T is published)."""
    return T.asfreq("M", how="end") + CUTOFF_MONTHS


def _quarterly_mean(s: pd.Series) -> pd.Series:
    s = s.dropna()
    g = s.groupby(s.index.asfreq("Q"))
    out = g.mean()[g.count() == 3]
    out.index = pd.PeriodIndex(out.index, freq="Q")
    return out


@dataclass
class Origin:
    T: pd.Period
    q: pd.DataFrame        # quarterly panel up to T; indicator tails may be NaN (ragged edge)
    io: dict | None        # latest published import shares, or None
    bis: dict | None       # latest published partner weights, or None


OWN_SA = ("cust_x", "cust_m")   # published not seasonally adjusted (review F5)


def stl_sa(s: pd.Series) -> pd.Series:
    """Seasonally adjust a monthly log series with robust STL (period 12), fitted on
    the data given only, i.e. inside the origin's window up to its cut-off (Tatu
    2026-12-11: STL per origin). Returns observed minus the STL seasonal."""
    from statsmodels.tsa.seasonal import STL
    s = s.dropna()
    if len(s) < 36:   # review round 3, F6: never pass an unadjusted series on silently
        raise ValueError(f"stl_sa: {len(s)} months, need at least 36 for a seasonal adjustment")
    x = pd.Series(s.to_numpy(), index=s.index.to_timestamp())
    seas = STL(x, period=12, robust=True).fit().seasonal.to_numpy()
    return pd.Series(s.to_numpy() - seas, index=s.index)


def at_origin(full: Full, T: pd.Period, start: pd.Period | None = None) -> Origin:
    """Everything published by T's cut-off, optionally from `start` (rolling window)."""
    T = pd.Period(T, freq="Q")
    c = cutoff(T) - 1          # months observed before the cut-off month
    q = full.q.loc[:T].copy()
    m0 = pd.Period(start, freq="Q").asfreq("M", "start") if start is not None else None
    for col in full.m.columns:
        s = full.m[col]
        s = s[s.index <= c - full.lags[col]]
        if col in OWN_SA:
            s = stl_sa(s if m0 is None else s[s.index >= m0])
        q[col] = _quarterly_mean(s).reindex(q.index)
    # foreign demand: partner IP weighted with the latest published BIS weights
    years = [y for y in full.bis if y + BIS_PUBLICATION_LAG <= T.year]
    bis = full.bis[max(years)] if years else None
    wts = bis or {p: 1 / len(PARTNERS) for p in PARTNERS}
    ips = pd.DataFrame({p: q[f"ip_{p.lower()}"] for p in PARTNERS})
    q["fdem"] = np.log((np.exp(ips) * pd.Series(wts)).sum(axis=1, min_count=len(PARTNERS)))
    q["q_comp"] = -q["reer"]
    ioy = [y for y in full.io if y + IO_PUBLICATION_LAG <= T.year]
    io = full.io[max(ioy)] if ioy else None
    sh = io or {"c_priv": 1.0, "c_pub": 1.0, "gfcf": 1.0, "x_vol": 1.0}
    comps = ["c_priv", "c_pub", "gfcf", "x_vol"]
    lvl = pd.DataFrame({k: np.exp(q[k]) * sh[k] for k in comps})
    q["d_imp"] = np.log(lvl.sum(axis=1, min_count=len(comps)))
    q["rel_pm"] = q["m_p"] - q["dd_p"]
    if start is not None:
        q = q.loc[pd.Period(start, freq="Q"):]
    return Origin(T=T, q=q, io=io, bis=bis)
