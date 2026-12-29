"""Step 1 of 3: download the data and prepare the DSGE's inputs.

    python step1_data.py                          # download the latest data
    python step1_data.py --origin 2026Q3          # as if at an earlier quarter
    python step1_data.py --from-folder runs/2026Q3/<run>/downloads     # reuse saved downloads

Writes a new folder runs/<origin>/<date>_<time>/ with downloads/ (the files unchanged, and
a manifest) and data/: levels.csv (the 17 observed series, log levels), calibration.json
(shares, import contents, fuel share, labour share) and info.json.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import shutil
import sys
from pathlib import Path

import common as C  # sets the numerical environment before numpy is imported
import download as DL

import numpy as np
import pandas as pd

from findsge.dataset import OBS, START, close_accounts, leontief_content

DELAY, LAGS = C.SETTINGS["publication_delay_months"], C.SETTINGS["publication_lags"]
REGIONS = list(C.SETTINGS["cpb_regions"])


# ============================================================================ where the data come from
def _qna(items: list[str]) -> tuple:
    """Quarterly national accounts, table 132h: current prices and 2015 prices, original
    and seasonally adjusted."""
    return ("statfin", {"path": "ntp/132h.px", "query": [
        {"code": "taloustoimi_1_20180101", "selection": {"filter": "item", "values": items}},
        {"code": "contentscode", "selection": {"filter": "item",
                                               "values": ["tasmcp", "kausitcp", "tasmvv2015", "kausitvv2015"]}},
        {"code": "timeperiod_q", "selection": {"filter": "all", "values": ["*"]}}]})


def _eurostat(dataset: str, **filters) -> tuple:
    return ("eurostat", {"dataset": dataset, "params": {"format": "JSON", "lang": "EN", **filters}})


_TABLES = {"geo": "FI", "unit": "MIO_EUR", "sinceTimePeriod": "2010"}
SOURCES = {
    "FI_QNA_EXP_Q": _qna(["P6K", "P61K", "P62K"]),
    "FI_QNA_IMP_Q": _qna(["P7R", "P71R", "P72R"]),
    "FI_QNA_DEMAND_Q": _qna(["P3KS14_S15", "P3KS13", "P51K", "P52K", "USEX", "B1GMH"]),
    "WORLD_CPB_WTM_M": ("cpb", {"page": DL.CPB, "hops": ["trade-?monitor", r"\.xlsx?(\?|$)"]}),
    "EA_EUROSTAT_EURUSD_M": _eurostat("ert_bil_eur_m", currency="USD", statinfo="AVG", unit="NAC", freq="M"),
    "RATES_EUROSTAT_3M_Q": _eurostat("irt_st_q", int_rt="IRT_M3", freq="Q",
                                     geo=["EA", "SE", "UK", "US", "JP", "NO", "CH", "DK"]),
    "FI_EUROSTAT_NAQ_GDP_Q": _eurostat("namq_10_gdp", geo="FI", na_item=["B1GQ", "B1G", "D1", "D21X31"],
                                       unit=["CP_MEUR", "CLV15_MEUR"], s_adj="SCA", freq="Q"),
    "FI_EUROSTAT_NAQ_EMP_Q": _eurostat("namq_10_a10_e", geo="FI", na_item=["EMP_DC", "SAL_DC"],
                                       unit=["THS_PER", "THS_HW"], s_adj="SCA", freq="Q"),
    "FI_NAIO_IOT_IXI_TOTAL_A": _eurostat("naio_10_cp1750", stk_flow="TOTAL", **_TABLES),
    "FI_NAIO_IOT_IXI_IMP_A": _eurostat("naio_10_cp1750", stk_flow="IMP", **_TABLES),
    "FI_NAIO_USE_BP_TOTAL_A": _eurostat("naio_10_cp1610", stk_flow="TOTAL", **_TABLES),
    "FI_BIS_EER_M": ("bis_csv", {"url": DL.BIS_EER + "M.N+R.B+N.FI/all", "params": {"format": "csv"}}),
    "PARTNERS_BIS_EER_M": ("bis_csv", {"url": DL.BIS_EER + "M.N+R.B+N.DE+SE+US+NL+CN+NO+PL+GB+XM/all",
                                       "params": {"format": "csv"}}),
    "BIS_EER_WEIGHTS_BROAD": ("bis_weights", {"url": DL.BIS_WEIGHTS}),
}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--origin", help="as if at this quarter, e.g. 2026Q3 (default: latest)")
    ap.add_argument("--from-folder", type=Path, help="read the downloads/ folder of an earlier run instead")
    a = ap.parse_args()
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    downloads = a.from_folder or C.RUNS / f"downloads_{stamp}"
    if not a.from_folder:
        DL.download_all(SOURCES, downloads)
    raw, manifest = DL.read_downloads(SOURCES, downloads)

    lv = national(raw)
    complete = lv.dropna().index.max()
    T = C.quarter(a.origin) if a.origin else complete
    if T > complete:
        sys.exit(f"--origin {T} is after the last quarter with all national data ({complete})")
    levels = levels_at(raw, T)
    calib = calibration(raw, T)

    folder = C.RUNS / str(T) / stamp
    (folder / "data").mkdir(parents=True)               # fails rather than overwrite an earlier run
    C.write_levels(levels, folder / "data" / "levels.csv")
    C.write_json(calib, folder / "data" / "calibration.json")
    C.write_json({"origin": str(T), "euro_to_finland": euro_to_finland(raw, T), "series": manifest,
                  "data": f"read from {a.from_folder}" if a.from_folder else f"downloaded {dt.date.today()}"},
                 folder / "data" / "info.json")
    if not a.from_folder:
        shutil.move(str(downloads), folder / "downloads")
    print(f"Forecast origin {T}; input-output table of {calib['io_year']}")
    for v in OBS:
        last = levels[v].last_valid_index()
        if last != T:
            print(f"  {v}: published to {last}; the model treats later quarters as missing")
    print(f"wrote {folder / 'data'}")


# ============================================================================ reading series
def quarterly(raw: dict, sid: str, **select) -> pd.Series:
    d = raw[sid]
    for k, v in select.items():
        d = d[d[k] == v]
    idx = pd.PeriodIndex([str(p).replace("-", "") for p in d["period"]], freq="Q")
    return pd.Series(d["value"].to_numpy(float), index=idx).sort_index()


def monthly(raw: dict, sid: str, **select) -> pd.Series:
    d = raw[sid]
    for k, v in select.items():
        d = d[d[k] == v]
    if d.empty:
        sys.exit(f"{sid} has no data for {select}: the source has changed its codes")
    s = pd.Series(d["value"].to_numpy(float), index=pd.PeriodIndex(d["period"].astype(str), freq="M"))
    return np.log(s.groupby(level=0).last().sort_index())


def quarterly_mean(s: pd.Series) -> pd.Series:
    """Means of the complete quarters of a monthly series."""
    s = s.dropna()
    g = s.groupby(s.index.asfreq("Q"))
    out = g.mean()[g.count() == 3]
    out.index = pd.PeriodIndex(out.index, freq="Q")
    return out


def published(s: pd.Series, delay: int, T: pd.Period) -> pd.Series:
    """Quarterly means of the months published by T's cut-off."""
    cutoff = T.asfreq("M", how="end") + C.SETTINGS["timing"]["cutoff_months_after_quarter"]
    return quarterly_mean(s[s.index <= cutoff - 1 - delay])


def latest(years, T: pd.Period, lag: int, what: str) -> int:
    ok = [y for y in years if y + lag <= T.year]
    if not ok:
        sys.exit(f"No {what} published by {T}")
    return max(ok)


# ============================================================================ the 17 observed series
def _accounts(raw: dict, sid: str, item: str, measure: str) -> pd.Series:
    return quarterly(raw, sid, taloustoimi_1_20180101=item, contentscode=measure)


def national(raw: dict) -> pd.DataFrame:
    """Finnish series, log levels: volumes at 2015 prices, implicit deflators, pay per hour
    of employees, hours of all employed."""
    value, volume = "kausitcp", "kausitvv2015"
    out = {}
    for v, p, sid, item in (("x", "px", "FI_QNA_EXP_Q", "P6K"), ("m", "pm", "FI_QNA_IMP_Q", "P7R"),
                            ("c", "pc", "FI_QNA_DEMAND_Q", "P3KS14_S15"), ("inv", None, "FI_QNA_DEMAND_Q", "P51K"),
                            ("g", None, "FI_QNA_DEMAND_Q", "P3KS13"), ("y", None, "FI_QNA_DEMAND_Q", "B1GMH")):
        out[v] = np.log(_accounts(raw, sid, item, volume))
        if p:
            out[p] = np.log(_accounts(raw, sid, item, value)) - out[v]
    pay = quarterly(raw, "FI_EUROSTAT_NAQ_GDP_Q", na_item="D1", unit="CP_MEUR")
    hours = {k: quarterly(raw, "FI_EUROSTAT_NAQ_EMP_Q", na_item=k, unit="THS_HW", nace_r2="TOTAL")
             for k in ("SAL_DC", "EMP_DC")}
    out["w"], out["n"] = np.log(pay / hours["SAL_DC"]), np.log(hours["EMP_DC"])
    return pd.DataFrame(out)


def region_weights(raw: dict, T: pd.Period) -> pd.Series:
    """Finland's BIS broad trade weights summed by CPB region (partners in no region left out)."""
    w = raw["BIS_EER_WEIGHTS_BROAD"]
    w = w[w["eer_for"] == "FI"]
    end = w["period"].astype(str).str.split("_").str[1].astype(int)
    w = w[end == latest(end.unique(), T, LAGS["trade_weights_years"], "trade weights")]
    region = {iso: r for r, members in C.SETTINGS["cpb_regions"].items() for iso in members}
    s = w["value"].astype(float).groupby(w["weight_on"].map(region)).sum().reindex(REGIONS).fillna(0.0)
    return s / s.sum()


def levels_at(raw: dict, T: pd.Period) -> pd.DataFrame:
    """All observed series in log levels as published by T's cut-off. Foreign prices are in
    the partners' own currencies: dollar price - log(dollars per euro) - s, where s is minus
    Finland's nominal effective rate (up = weaker euro). i: quarterly rate."""
    lv = national(raw)
    lv = lv.reindex(pd.period_range(lv.index.min(), T, freq="Q"))
    w = region_weights(raw, T)

    def world(kind: str) -> pd.Series:
        q = pd.DataFrame({r: published(monthly(raw, "WORLD_CPB_WTM_M", code=kind.format(r)), DELAY["cpb"], T)
                          for r in REGIONS}).dropna()
        return np.log((np.exp(q) * w).sum(axis=1)).reindex(lv.index)
    eurusd = published(monthly(raw, "EA_EUROSTAT_EURUSD_M"), DELAY["eurusd"], T).reindex(lv.index)
    s = -published(monthly(raw, "FI_BIS_EER_M", EER_TYPE="N", EER_BASKET="B"), DELAY["neer"], T).reindex(lv.index)
    energy = published(monthly(raw, "WORLD_CPB_WTM_M", code="hfl_w1_pdmi_nn"), DELAY["cpb"], T).reindex(lv.index)
    lv["ystar"] = world("mgz_{}_qnmi_sn") - np.log(100.0)          # partners' import volumes
    lv["pcx_f"] = world("xgz_{}_pdmi_sn") - eurusd - s             # competitors' export prices
    lv["pmx_f"] = world("mgz_{}_pdmi_sn") - eurusd - s             # world prices of imported goods
    lv["pe_f"] = energy - eurusd - s
    lv["s"] = s
    lv["i"] = quarterly(raw, "RATES_EUROSTAT_3M_Q", geo="EA").reindex(lv.index) / 400.0
    return lv.loc[:T, OBS]


# ============================================================================ calibration
def industries(codes) -> list[str]:
    """Industry columns of an input-output table (A01, C10-12, P ...), not final uses or totals."""
    return [c for c in codes if (len(c) == 1 and c.isalpha()) or (re.match(r"^[A-Z]\d", c) and not c.startswith("P"))]


FINAL_USES = {"c": ["P3_S14", "P3_S15"], "g": ["P3_S13"], "inv": ["P51G"], "x": ["P6"]}


def import_content(raw: dict, year: str) -> dict:
    """Total (direct plus embodied) import content of each final use at basic prices."""
    t, m = (d[d["period"] == year].pivot_table(index="ind_ava", columns="ind_use", values="value", aggfunc="last")
            for d in (raw["FI_NAIO_IOT_IXI_TOTAL_A"], raw["FI_NAIO_IOT_IXI_IMP_A"]))
    inds = [c for c in industries(t.columns) if c in t.index and t.loc["P1", c] > 0]
    uses = sorted({u for v in FINAL_USES.values() for u in v})
    m = m.reindex(index=inds, columns=inds + uses).fillna(0.0)
    dom = t.reindex(index=inds, columns=inds + uses).fillna(0.0) - m
    X = t.loc["P1", inds].to_numpy(float)
    Ad, am = dom[inds].to_numpy() / X, m[inds].to_numpy().sum(axis=0) / X
    return {k: leontief_content(Ad, am, dom[u].sum(axis=1).to_numpy(), float(m[u].to_numpy().sum()))
            for k, u in FINAL_USES.items()}


def fuel_share(raw: dict, year: str) -> float:
    """Refined petroleum products as a share of household consumption at basic prices."""
    d = raw["FI_NAIO_USE_BP_TOTAL_A"]
    d = d[(d["period"] == year) & d["ind_use"].isin(FINAL_USES["c"])]
    fuel, total = (d[d["prd_ava"] == k]["value"].sum() for k in ("CPA_C19", "CPA_TOTAL"))
    if not fuel > 0 or not total > 0:
        sys.exit(f"The use table of {year} has no household purchases of refined fuels (CPA_C19)")
    return float(fuel / total)


def calibration(raw: dict, T: pd.Period) -> dict:
    years = raw["FI_NAIO_IOT_IXI_TOTAL_A"]["period"].astype(int).unique()
    year = str(latest(years, T, LAGS["input_output_years"], "input-output table"))
    gdp = _accounts(raw, "FI_QNA_DEMAND_Q", "B1GMH", "kausitcp")
    nominal = {k: float((_accounts(raw, sid, item, "kausitcp") / gdp).loc[START:T].mean()) for k, sid, item in (
        ("c", "FI_QNA_DEMAND_Q", "P3KS14_S15"), ("inv", "FI_QNA_DEMAND_Q", "P51K"),
        ("g", "FI_QNA_DEMAND_Q", "P3KS13"), ("x", "FI_QNA_EXP_Q", "P6K"), ("m", "FI_QNA_IMP_Q", "P7R"))}
    pay, added = (quarterly(raw, "FI_EUROSTAT_NAQ_GDP_Q", na_item=k, unit="CP_MEUR") for k in ("D1", "B1G"))
    employees, employed = (quarterly(raw, "FI_EUROSTAT_NAQ_EMP_Q", na_item=k, unit="THS_PER", nace_r2="TOTAL")
                           for k in ("SAL_DC", "EMP_DC"))
    labour = float((pay * employed / employees / added).loc[START:T].mean())    # self-employed at the average wage
    return close_accounts(nominal, import_content(raw, year), fuel_share(raw, year), labour, int(year))


def euro_to_finland(raw: dict, T: pd.Period) -> float:
    """Percent change in Finland's effective rate when the euro's own changes one percent
    (OLS on quarterly log changes, 2000Q1 to T)."""
    fi, ea = (published(monthly(raw, sid, EER_TYPE="N", EER_BASKET="B", REF_AREA=area), DELAY["neer"], T)
              .loc[START:T].diff().dropna() for sid, area in (("FI_BIS_EER_M", "FI"), ("PARTNERS_BIS_EER_M", "XM")))
    ea, fi = ea - ea.mean(), fi - fi.mean()
    return float((ea * fi).sum() / (ea ** 2).sum())


if __name__ == "__main__":
    main()
