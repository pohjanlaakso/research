"""Step 1 of 3: download the data and prepare the model inputs.

    python step1_data.py                          # download the latest data from the sources
    python step1_data.py --origin 2026Q3          # forecast as if at an earlier quarter
    python step1_data.py --from-folder runs/2026Q3/<run>/downloads  # reuse saved downloads, offline

What it does, in order:

  1. Download every series in SOURCES (below: the URL and request of each) and save the
     files unchanged in downloads/, with a manifest of when they were fetched. If a
     source that only the factor model uses fails, the BVAR is still prepared.
  2. Tidy them into one quarterly and one monthly table of log levels.
  3. Pick the forecast origin T: the latest quarter with national accounts data.
  4. Keep only what was published by T's cut-off (end of the second month after T,
     minus each indicator's publication delay), and build the inputs of each model.
  5. Write the files steps 2 and 3 read, and info.json, which records where every number
     came from.

Every run gets a new folder, runs/<T>/<date>_<time>/. Nothing earlier is overwritten.
"""
from __future__ import annotations

import argparse
import datetime as dt
import shutil
import sys
from pathlib import Path

import common as C  # sets the numerical environment before numpy is imported
import download as DL

import numpy as np
import pandas as pd

REGIONS = list(C.SETTINGS["cpb_regions"])          # CPB region codes, in a fixed order
LAGS = C.SETTINGS["publication_lags"]


# ============================================================================ where the data come from
# Base addresses (STATFIN, TULLI, ...) and the code that downloads and reads each kind of source
# are in download.py.


def _statfin_items(table_items: list[str]) -> list[dict]:
    """PxWeb query of quarterly national accounts table 132h: the given items, current
    prices and 2015 prices, original and seasonally adjusted, all quarters."""
    return [{"code": "taloustoimi_1_20180101", "selection": {"filter": "item", "values": table_items}},
            {"code": "contentscode", "selection": {"filter": "item",
                                                   "values": ["tasmcp", "kausitcp", "tasmvv2015", "kausitvv2015"]}},
            {"code": "timeperiod_q", "selection": {"filter": "all", "values": ["*"]}}]


def _tulli_sitc(cube: str) -> dict:
    """Customs goods trade by SITC section, all countries ("00"), imports (1) and
    exports (2), value in euro (V1), every month."""
    return {"lang": "en", "atype": "data", "konv": "json-stat",
            "ifile": f"/DATABASE/01 ULKOMAANKAUPPATILASTOT/02 SITC/{cube}",
            "Classification of Products SITC1": "=ALL", "Time period": "=ALL",
            "Continents and groups": "00", "Flow": '1"2', "Indicators": "V1"}


UNIDO_ACTIVITIES = ["B", "C", "10", "11", "12", "13", "14", "15", "16", "17", "18", "19", "20", "21",
                    "22", "23", "24", "25", "26", "27", "28", "29", "30", "31", "32", "33", "D", "E"]
UNIDO_COUNTRIES = {"FIN": "246", "DEU": "276", "SWE": "752", "USA": "840", "NLD": "528",
                   "CHN": "156", "NOR": "578", "POL": "616", "GBR": "826"}   # ISO numeric codes

# Every series: (how to download it, the request). Monthly industrial production is the
# seasonally adjusted index (UNIDO variable 53); the models use manufacturing (ISIC C).
SOURCES = {
    "FI_QNA_EXP_Q": ("statfin", {"path": "ntp/132h.px", "query": _statfin_items(["P6K", "P61K", "P62K"])}),
    "FI_QNA_IMP_Q": ("statfin", {"path": "ntp/132h.px", "query": _statfin_items(["P7R", "P71R", "P72R"])}),
    "FI_QNA_DEMAND_Q": ("statfin", {"path": "ntp/132h.px", "query": _statfin_items(
        ["P3KS14_S15", "P3KS13", "P51K", "P52K", "USEX", "B1GMH"])}),
    "FI_PRICE_EXPIMP_M": ("statfin", {"path": "thi/13m8.px", "query": [   # export (4) and import (5) price index, 2021=100
        {"code": "cpa_6_20180101", "selection": {"filter": "item", "values": ["SSS"]}},
        {"code": "thi_hinkasind_1_20180101", "selection": {"filter": "item", "values": ["4", "5"]}},
        {"code": "contentscode", "selection": {"filter": "item", "values": ["thi-pisteluku21"]}},
        {"code": "timeperiod_m", "selection": {"filter": "all", "values": ["*"]}}]}),
    "FI_TULLI_SITC1_HIST_M": ("tulli", _tulli_sitc("ULJAS_SITC2")),    # older table (to 2016)
    "FI_TULLI_SITC1_M": ("tulli", _tulli_sitc("ULJAS_SITC")),          # current table
    "WORLD_CPB_WTM_M": ("cpb", {"page": DL.CPB, "hops": ["trade-?monitor", r"\.xlsx?(\?|$)"]}),
    **{f"{iso}_UNIDO_IIP_SA_M": ("unido", {"dataset": "IIP", "countryCode": code, "variableCode": "53",
                                           "activityCodes": UNIDO_ACTIVITIES})
       for iso, code in UNIDO_COUNTRIES.items()},
    "FI_BIS_EER_M": ("bis_csv", {"url": DL.BIS_EER + "M.N+R.B+N.FI/all", "params": {"format": "csv"}}),
    "BIS_EER_WEIGHTS_BROAD": ("bis_weights", {"url": DL.BIS_WEIGHTS}),
    "FI_NAIO_USE_BP_IMP_A": ("eurostat", {"dataset": "naio_10_cp1610", "params": {
        "format": "JSON", "lang": "EN", "geo": "FI", "unit": "MIO_EUR", "stk_flow": "IMP", "sinceTimePeriod": "2010"}}),
    "FI_NAIO_USE_BP_TOTAL_A": ("eurostat", {"dataset": "naio_10_cp1610", "params": {
        "format": "JSON", "lang": "EN", "geo": "FI", "unit": "MIO_EUR", "stk_flow": "TOTAL", "sinceTimePeriod": "2010"}}),
}
# What the BVAR needs. The other series feed only the factor model (step 3).
BVAR_SOURCES = ["FI_QNA_EXP_Q", "FI_QNA_IMP_Q", "FI_QNA_DEMAND_Q", "WORLD_CPB_WTM_M", "FIN_UNIDO_IIP_SA_M",
                "FI_BIS_EER_M", "BIS_EER_WEIGHTS_BROAD", "FI_NAIO_USE_BP_IMP_A", "FI_NAIO_USE_BP_TOTAL_A"]
FACTOR_MODEL_ONLY = [sid for sid in SOURCES if sid not in BVAR_SOURCES]
IP_SERIES = [f"{iso}_UNIDO_IIP_SA_M" for iso in UNIDO_COUNTRIES]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--origin", help="forecast as if at this quarter, e.g. 2026Q3 (default: latest)")
    ap.add_argument("--from-folder", type=Path,
                    help="read the files saved by an earlier run (its downloads/ folder) instead of downloading")
    a = ap.parse_args()

    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")

    # 1. Get the series
    if a.from_folder:
        downloads = a.from_folder
        print(f"Reading saved downloads from {downloads}")
    else:
        # downloaded into runs/ first, so the files are kept even if a later step fails
        downloads = C.RUNS / f"downloads_{stamp}"
        DL.download_all(SOURCES, downloads, optional=FACTOR_MODEL_ONLY)
    raw, manifest = DL.read_downloads(SOURCES, downloads, optional=FACTOR_MODEL_ONLY)
    missing = [sid for sid in SOURCES if sid not in raw]           # factor-model series only

    # 2. Tidy
    quarterly = national_accounts(raw)
    monthly = monthly_indicators(raw)
    lags = publication_delays(monthly)
    region_weights = cpb_region_weights(raw["BIS_EER_WEIGHTS_BROAD"])
    import_shares = input_output_import_shares(raw)

    # 3. Origin
    latest = quarterly[["x_vol", "m_vol"]].dropna().index.max()
    origin = C.quarter(a.origin) if a.origin else latest
    if origin > latest:
        sys.exit(f"--origin {origin} is after the last quarter with national accounts data ({latest})")
    print(f"Forecast origin {origin}: national accounts to {origin}, monthly data published by "
          f"the end of {C.cutoff_month(origin)}")

    # 4. Model inputs at the origin
    bvar, bvar_notes = bvar_inputs(quarterly, monthly, lags, region_weights, import_shares, origin)
    warn_if_late(monthly, lags, origin)
    dfm = None if missing else dfm_inputs(quarterly, monthly, lags, origin)
    history = quarterly[["x_vol", "m_vol", "x_p", "m_p", "x_val", "m_val"]].loc[:origin]

    # 5. Write
    folder = C.run_folder(origin) / stamp
    folder.mkdir(parents=True)                   # fails rather than overwrite an earlier run
    out = folder / "data"
    C.write_table(bvar, out / "bvar_quarterly.csv")
    if dfm:
        C.write_table(dfm[0], out / "dfm_monthly.csv")
        C.write_table(dfm[1], out / "dfm_quarterly.csv")
    C.write_table(history, out / "history.csv")
    if not a.from_folder:                        # keep this run's downloads next to its data
        shutil.move(str(downloads), folder / "downloads")
    C.write_json({
        "origin": str(origin),
        "cutoff_month": str(C.cutoff_month(origin)),
        "data": f"read from {a.from_folder}" if a.from_folder else "downloaded " + dt.date.today().isoformat(),
        "series": manifest,
        "factor_model_series_missing": missing,
        "publication_delay_months": lags,
        "bvar": bvar_notes,
    }, out / "info.json")
    print(f"BVAR data: {bvar.index[0]} to {bvar.index[-1]}, {bvar.shape[1]} variables")
    for col, n in bvar_notes["edge_filled_quarters"].items():
        print(f"  {col}: last {n} quarter(s) not yet published, extended by an AR(1) on its changes")
    if dfm:
        print(f"DFM data: monthly to {dfm[0].dropna(how='all').index[-1]}, quarterly to {dfm[1].index[-1]}")
    else:
        print(f"DFM data: NOT prepared, no data for {', '.join(missing)}. The BVAR (step 2) does not use "
              "them; the factor model (step 3) cannot run.")
    print(f"wrote {out}")


# ============================================================================ 2. tidy
def national_accounts(raw: dict) -> pd.DataFrame:
    """Quarterly national accounts in log levels (published seasonally and working-day
    adjusted): volumes at reference-year 2015 prices, values at current prices, and the
    implicit price deflators (log value minus log volume)."""
    def series(sid: str, item: str, measure: str) -> pd.Series:
        d = raw[sid]
        d = d[(d["taloustoimi_1_20180101"] == item) & (d["contentscode"] == measure)]
        return pd.Series(d["value"].to_numpy(float), index=pd.PeriodIndex(d["period"], freq="Q")).sort_index()

    volume, value = "kausitvv2015", "kausitcp"
    exp, imp, dem = "FI_QNA_EXP_Q", "FI_QNA_IMP_Q", "FI_QNA_DEMAND_Q"
    q = np.log(pd.DataFrame({
        "x_vol": series(exp, "P6K", volume),         # exports of goods and services
        "x_val": series(exp, "P6K", value),
        "m_vol": series(imp, "P7R", volume),         # imports of goods and services
        "m_val": series(imp, "P7R", value),
        "c_priv": series(dem, "P3KS14_S15", volume),  # household + NPISH consumption
        "c_pub": series(dem, "P3KS13", volume),       # government consumption
        "gfcf": series(dem, "P51K", volume),          # fixed investment
        "dd_vol": series(dem, "USEX", volume),        # total domestic demand
        "dd_val": series(dem, "USEX", value),
    }))
    q["x_p"] = q["x_val"] - q["x_vol"]
    q["m_p"] = q["m_val"] - q["m_vol"]
    q["dd_p"] = q["dd_val"] - q["dd_vol"]
    return q


def _month(p) -> pd.Period:
    s = str(p).replace(" ", "").replace("M", "-")
    if len(s) == 6 and s.isdigit():
        s = s[:4] + "-" + s[4:]
    return pd.Period(s, freq="M")


def _monthly(df: pd.DataFrame, **select) -> pd.Series:
    for column, value in select.items():
        df = df[df[column] == value]
    s = pd.Series(df["value"].to_numpy(float), index=[_month(p) for p in df["period"]])
    return s.groupby(level=0).last().sort_index()


def monthly_indicators(raw: dict) -> pd.DataFrame:
    """Monthly indicators in log levels from January 1990. A factor-model series whose
    download failed is left out."""
    m = {}
    old, new = raw.get("FI_TULLI_SITC1_HIST_M"), raw.get("FI_TULLI_SITC1_M")
    for flow, name in (("2", "cust_x"), ("1", "cust_m")):        # Customs: 2 = exports, 1 = imports
        if old is None or new is None:
            continue
        h = _monthly(old, **{"Classification of Products SITC1": "0-9", "Flow": flow})
        n = _monthly(new, **{"Classification of Products SITC1": "0-9", "Flow": flow})
        m[name] = pd.concat([h[h.index < n.index.min()], n])      # old table until the new one starts
    if "FI_PRICE_EXPIMP_M" in raw:
        prices = raw["FI_PRICE_EXPIMP_M"]
        m["price_x"] = _monthly(prices, thi_hinkasind_1_20180101="4")    # export price index
        m["price_m"] = _monthly(prices, thi_hinkasind_1_20180101="5")    # import price index
    cpb = raw["WORLD_CPB_WTM_M"]
    m["world_trade"] = _monthly(cpb, code="tgz_w1_qnmi_sn")          # world trade volume
    m["ea_imports"] = _monthly(cpb, code="mgz_e6_qnmi_sn")           # euro area import volume
    for r in REGIONS:                                                # import volume of each region
        m[f"mv_{r}"] = _monthly(cpb, code=f"mgz_{r}_qnmi_sn")
    for sid in IP_SERIES:                           # manufacturing production
        if sid in raw:
            m["ip_" + sid[:3].lower()] = _monthly(raw[sid], a="C")   # ip_fin, ip_deu, ...
    m["reer"] = _monthly(raw["FI_BIS_EER_M"], EER_TYPE="R", EER_BASKET="B")
    m = np.log(pd.DataFrame(m))
    return m[m.index >= pd.Period("1990-01", freq="M")]


def publication_delays(monthly: pd.DataFrame) -> dict[str, int]:
    """Publication delay of each monthly series, in months (settings.toml
    [publication_delay_months]). CPB series share one release, so one delay."""
    delay = C.SETTINGS["publication_delay_months"]
    return {c: delay["world_trade" if c == "ea_imports" or c.startswith("mv_") else c] for c in monthly.columns}


def warn_if_late(monthly: pd.DataFrame, lags: dict, origin: pd.Period) -> None:
    """Say so when a file ends before the last month its usual publication delay promises."""
    for c in monthly.columns:
        last, due = monthly[c].last_valid_index(), C.cutoff_month(origin) - 1 - lags[c]
        if not c.startswith("mv_") and last < due:
            print(f"  note: {c} ends in {last}, but {due} was expected by the cut-off. Either the source is "
                  "late, step 1 was run before the end of the cut-off month, or the delay in settings.toml is wrong.")


def cpb_region_weights(weights: pd.DataFrame) -> dict[int, tuple[dict, dict]]:
    """Finland's BIS broad trade weights summed by CPB region and normalised, per weight
    period (keyed by its last year). Also returns the partners in no region (dropped)."""
    w = weights[weights["eer_for"] == "FI"]
    region_of = {iso: r for r, members in C.SETTINGS["cpb_regions"].items() for iso in members}
    out = {}
    for period in w["period"].unique():
        end_year = int(str(period).split("_")[1])
        by_partner = w[w["period"] == period].set_index("weight_on")["value"].astype(float)
        region_weight = {r: 0.0 for r in REGIONS}
        dropped = {}
        for iso, v in by_partner.items():
            if iso in region_of:
                region_weight[region_of[iso]] += v
            elif v > 0:
                dropped[iso] = float(v)
        total = sum(region_weight.values())
        out[end_year] = ({r: x / total for r, x in region_weight.items()}, dropped)
    return out


def input_output_import_shares(raw: dict) -> dict[int, dict]:
    """Direct import content of each final use, per year, from the input-output use
    tables: imported use / total use of private and public consumption, investment and
    exports."""
    imports, total = raw["FI_NAIO_USE_BP_IMP_A"], raw["FI_NAIO_USE_BP_TOTAL_A"]
    uses = {"c_priv": ["P3_S14", "P3_S15"], "c_pub": ["P3_S13"], "gfcf": ["P51G"], "x_vol": ["P6"]}
    out = {}
    for year in sorted(imports["period"].unique()):
        a = imports[(imports.period == year) & (imports.prd_ava == "CPA_TOTAL")].set_index("ind_use")["value"]
        b = total[(total.period == year) & (total.prd_ava == "CPA_TOTAL")].set_index("ind_use")["value"]
        out[int(year)] = {k: float(a.reindex(v).sum() / b.reindex(v).sum()) for k, v in uses.items()}
    return out


# ============================================================================ 4. model inputs
def published(s: pd.Series, lag: int, origin: pd.Period) -> pd.Series:
    """The months of a monthly series published by the origin's cut-off."""
    return s[s.index <= C.cutoff_month(origin) - 1 - lag]


def quarterly_mean(s: pd.Series) -> pd.Series:
    """Quarterly means of the complete quarters of a monthly series."""
    s = s.dropna()
    g = s.groupby(s.index.asfreq("Q"))
    out = g.mean()[g.count() == 3]
    out.index = pd.PeriodIndex(out.index, freq="Q")
    return out


def latest_available(by_year: dict, origin: pd.Period, publication_lag: int):
    years = [y for y in by_year if y + publication_lag <= origin.year]
    if not years:
        sys.exit(f"No weights published by {origin} (needs a year <= {origin.year - publication_lag})")
    return max(years), by_year[max(years)]


def bvar_inputs(quarterly, monthly, lags, region_weights, import_shares, origin):
    """The ten BVAR variables (settings.toml [bvar]) in log levels, from the estimation
    start to the origin, with indicator quarters not yet published extended to the origin."""
    q = quarterly.loc[:origin].copy()
    month = lambda col: quarterly_mean(published(monthly[col], lags[col], origin)).reindex(q.index)

    q["ip_fin"] = month("ip_fin")
    q["world_trade"] = month("world_trade")
    q["q_comp"] = -month("reer")                     # a weaker real exchange rate = more competitive

    # import-weighted domestic demand: final uses weighted by their direct import content
    io_year, shares = latest_available(import_shares, origin, LAGS["input_output_years"])
    parts = ["c_priv", "c_pub", "gfcf", "x_vol"]
    q["d_imp"] = np.log(pd.DataFrame({k: np.exp(q[k]) * shares[k] for k in parts}).sum(axis=1, min_count=len(parts)))
    q["rel_pm"] = q["m_p"] - q["dd_p"]

    q = q.loc[C.quarter(C.SETTINGS["bvar"]["estimation_start"]):]

    # foreign demand: CPB regional import volumes (2021 = 100) weighted by Finland's trade weights
    w_year, (weights, dropped) = latest_available(region_weights, origin, LAGS["trade_weights_years"])
    regions = pd.DataFrame({r: quarterly_mean(published(monthly[f"mv_{r}"], lags[f"mv_{r}"], origin))
                            for r in REGIONS}).dropna()
    q["fdem_cpb"] = (np.log((np.exp(regions) * pd.Series(weights)).sum(axis=1)) - np.log(100.0)).reindex(q.index)

    names = C.SETTINGS["bvar"]["variables"]
    indicators = ["fdem_cpb", "q_comp", "ip_fin", "world_trade", "d_imp", "rel_pm"]
    q, filled = extend_ragged_edge(q, indicators, origin)
    data = q[names].loc[:origin].dropna()
    if data.index[-1] != origin or len(data) != (data.index[-1] - data.index[0]).n + 1:
        sys.exit(f"BVAR data must run without gaps up to {origin}; got {data.index[0]}..{data.index[-1]} "
                 f"with {len(data)} rows")
    notes = {"trade_weights_period_ending": w_year, "trade_weights_dropped_partners": dropped,
             "input_output_year": io_year, "edge_filled_quarters": filled}
    return data, notes


def extend_ragged_edge(q: pd.DataFrame, columns: list[str], origin: pd.Period):
    """An indicator whose last quarter is before the origin is extended to the origin by
    an AR(1) on its quarterly changes, fitted on its own history in the sample."""
    q = q.copy()
    filled = {}
    for c in columns:
        s = q[c].loc[:origin]
        last = s.last_valid_index()
        if last is None or last >= origin:
            continue
        d = s.loc[:last].diff().dropna()
        if len(d) < 6:
            continue
        x, y = d.to_numpy()[:-1], d.to_numpy()[1:]
        a, b = np.linalg.lstsq(np.column_stack([np.ones_like(x), x]), y, rcond=None)[0]
        level, change = s.loc[last], d.iloc[-1]
        for p in pd.period_range(last + 1, origin, freq="Q"):
            change = a + b * change
            level = level + change
            q.loc[p, c] = level
        filled[c] = (origin - last).n
    return q, filled


def dfm_inputs(quarterly, monthly, lags, origin):
    """Monthly indicators of both factor blocks as published by the cut-off (log levels;
    Customs values seasonally adjusted here, as they are published unadjusted) and the
    quarterly national accounts series the model forecasts (log levels, to the origin)."""
    s = C.SETTINGS["dfm"]
    cols = {}
    for col in s["global_block"] + s["finland_block"]:
        x = published(monthly[col], lags[col], origin)
        cols[col] = seasonally_adjust(x) if col in ("cust_x", "cust_m") else x
    return pd.DataFrame(cols), quarterly[s["quarterly_series"]].loc[:origin]


def seasonally_adjust(s: pd.Series) -> pd.Series:
    """Robust STL (period 12) fitted on the published months only; observed minus seasonal."""
    from statsmodels.tsa.seasonal import STL
    s = s.dropna()
    if len(s) < 36:
        sys.exit(f"Seasonal adjustment needs at least 36 months, got {len(s)}")
    seasonal = STL(pd.Series(s.to_numpy(), index=s.index.to_timestamp()), period=12, robust=True).fit().seasonal
    return pd.Series(s.to_numpy() - seasonal.to_numpy(), index=s.index)

if __name__ == "__main__":
    main()
