"""Step 1 of 3: download the data and prepare the model inputs.

    python step1_data.py                          # download the latest data from the sources
    python step1_data.py --origin 2026Q3          # forecast as if at an earlier quarter
    python step1_data.py --from-folder runs/2026Q3/downloads    # reuse saved downloads, offline

What it does, in order:

  1. Download every series in SOURCES (below: the URL and request of each) and save the
     files unchanged in runs/<T>/downloads/, with a manifest of when they were fetched.
  2. Tidy them into one quarterly and one monthly table of log levels.
  3. Pick the forecast origin T: the latest quarter with national accounts data.
  4. Keep only what was published by T's cut-off (end of the second month after T,
     minus each indicator's publication delay), and build the inputs of each model.
  5. Write runs/<T>/data/: the files steps 2 and 3 read, and info.json, which records
     where every number came from.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import re
import shutil
import sys
import time
from itertools import product
from pathlib import Path
from urllib.parse import urljoin

import common as C  # sets the numerical environment before numpy is imported

import numpy as np
import pandas as pd

REGIONS = list(C.SETTINGS["cpb_regions"])          # CPB region codes, in a fixed order
LAGS = C.SETTINGS["publication_lags"]


# ============================================================================ where the data come from
STATFIN = "https://pxdata.stat.fi/PxWeb/api/v1/en/StatFin/"                   # Statistics Finland PxWeb API
TULLI = "https://uljas.tulli.fi/uljas/graph/api.aspx"                        # Finnish Customs Uljas API
CPB = "https://www.cpb.nl/en"                                                # CPB World Trade Monitor
UNIDO = "https://stat.unido.org/"                                            # UNIDO statistics portal API
BIS_EER = "https://stats.bis.org/api/v1/data/WS_EER/M.N+R.B+N.FI/all"        # BIS effective exchange rates
BIS_WEIGHTS = "https://www.bis.org/statistics/eer/weightsb.xlsx"             # BIS broad trade weights
EUROSTAT = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"   # Eurostat API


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
    "WORLD_CPB_WTM_M": ("cpb", {"page": CPB, "hops": ["trade-?monitor", r"\.xlsx?(\?|$)"]}),
    **{f"{iso}_UNIDO_IIP_SA_M": ("unido", {"dataset": "IIP", "countryCode": code, "variableCode": "53",
                                           "activityCodes": UNIDO_ACTIVITIES})
       for iso, code in UNIDO_COUNTRIES.items()},
    "FI_BIS_EER_M": ("bis_csv", {"url": BIS_EER, "params": {"format": "csv"}}),
    "BIS_EER_WEIGHTS_BROAD": ("bis_weights", {"url": BIS_WEIGHTS}),
    "FI_NAIO_USE_BP_IMP_A": ("eurostat", {"dataset": "naio_10_cp1610", "params": {
        "format": "JSON", "lang": "EN", "geo": "FI", "unit": "MIO_EUR", "stk_flow": "IMP", "sinceTimePeriod": "2010"}}),
    "FI_NAIO_USE_BP_TOTAL_A": ("eurostat", {"dataset": "naio_10_cp1610", "params": {
        "format": "JSON", "lang": "EN", "geo": "FI", "unit": "MIO_EUR", "stk_flow": "TOTAL", "sinceTimePeriod": "2010"}}),
}
IP_SERIES = [f"{iso}_UNIDO_IIP_SA_M" for iso in UNIDO_COUNTRIES]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--origin", help="forecast as if at this quarter, e.g. 2026Q3 (default: latest)")
    ap.add_argument("--from-folder", type=Path,
                    help="read the files saved by an earlier run (its downloads/ folder) instead of downloading")
    a = ap.parse_args()

    # 1. Get the series
    if a.from_folder:
        downloads = a.from_folder
        print(f"Reading saved downloads from {downloads}")
    else:
        # downloaded into runs/ first, so the files are kept even if a later step fails
        downloads = C.RUNS / ("downloads_" + dt.datetime.now().strftime("%Y%m%d_%H%M%S"))
        download_all(downloads)
    raw, manifest = read_downloads(downloads)

    # 2. Tidy
    quarterly = national_accounts(raw)
    monthly, source_of = monthly_indicators(raw)
    lags = release_lags(monthly, source_of, manifest)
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
    dfm_monthly, dfm_quarterly = dfm_inputs(quarterly, monthly, lags, origin)
    history = quarterly[["x_vol", "m_vol", "x_p", "m_p", "x_val", "m_val"]].loc[:origin]

    # 5. Write
    folder = C.run_folder(origin)
    if (folder / "data").exists():
        shutil.rmtree(folder / "data")
    out = folder / "data"
    C.write_table(bvar, out / "bvar_quarterly.csv")
    C.write_table(dfm_monthly, out / "dfm_monthly.csv")
    C.write_table(dfm_quarterly, out / "dfm_quarterly.csv")
    C.write_table(history, out / "history.csv")
    if not a.from_folder:                        # keep this run's downloads next to its data
        if (folder / "downloads").exists():
            shutil.rmtree(folder / "downloads")
        shutil.move(str(downloads), folder / "downloads")
    C.write_json({
        "origin": str(origin),
        "cutoff_month": str(C.cutoff_month(origin)),
        "data": f"read from {a.from_folder}" if a.from_folder else "downloaded " + dt.date.today().isoformat(),
        "series": manifest,
        "release_lag_months": lags,
        "bvar": bvar_notes,
    }, out / "info.json")
    print(f"BVAR data: {bvar.index[0]} to {bvar.index[-1]}, {bvar.shape[1]} variables")
    for col, n in bvar_notes["edge_filled_quarters"].items():
        print(f"  {col}: last {n} quarter(s) not yet published, extended by an AR(1) on its changes")
    print(f"DFM data: monthly to {dfm_monthly.dropna(how='all').index[-1]}, quarterly to {dfm_quarterly.index[-1]}")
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


def monthly_indicators(raw: dict) -> tuple[pd.DataFrame, dict]:
    """Monthly indicators in log levels from January 1990, and the series id each came from."""
    m, source = {}, {}
    old, new = raw["FI_TULLI_SITC1_HIST_M"], raw["FI_TULLI_SITC1_M"]
    for flow, name in (("2", "cust_x"), ("1", "cust_m")):        # Customs: 2 = exports, 1 = imports
        h = _monthly(old, **{"Classification of Products SITC1": "0-9", "Flow": flow})
        n = _monthly(new, **{"Classification of Products SITC1": "0-9", "Flow": flow})
        m[name] = pd.concat([h[h.index < n.index.min()], n])      # old table until the new one starts
        source[name] = "FI_TULLI_SITC1_M"
    prices = raw["FI_PRICE_EXPIMP_M"]
    m["price_x"] = _monthly(prices, thi_hinkasind_1_20180101="4")    # export price index
    m["price_m"] = _monthly(prices, thi_hinkasind_1_20180101="5")    # import price index
    source["price_x"] = source["price_m"] = "FI_PRICE_EXPIMP_M"
    cpb = raw["WORLD_CPB_WTM_M"]
    m["world_trade"] = _monthly(cpb, code="tgz_w1_qnmi_sn")          # world trade volume
    m["ea_imports"] = _monthly(cpb, code="mgz_e6_qnmi_sn")           # euro area import volume
    for r in REGIONS:                                                # import volume of each region
        m[f"mv_{r}"] = _monthly(cpb, code=f"mgz_{r}_qnmi_sn")
    for name in ["world_trade", "ea_imports"] + [f"mv_{r}" for r in REGIONS]:
        source[name] = "WORLD_CPB_WTM_M"
    for sid in IP_SERIES:                           # manufacturing production
        name = "ip_" + sid[:3].lower()                               # ip_fin, ip_deu, ...
        m[name] = _monthly(raw[sid], a="C")
        source[name] = sid
    m["reer"] = _monthly(raw["FI_BIS_EER_M"], EER_TYPE="R", EER_BASKET="B")
    source["reer"] = "FI_BIS_EER_M"
    m = np.log(pd.DataFrame(m))
    return m[m.index >= pd.Period("1990-01", freq="M")], source


def release_lags(monthly: pd.DataFrame, source_of: dict, manifest: dict) -> dict[str, int]:
    """Publication delay of each monthly series, in months: how many months before its
    vintage (download or release date) its last observation ends, minus one. Used to cut
    each series at the origin's cut-off as if it had been published on its usual delay."""
    lags = {}
    for col in monthly.columns:
        vintage = pd.Period(manifest[source_of[col]]["vintage"][:7], freq="M")
        last = monthly[col].dropna().index.max()
        lags[col] = max(0, (vintage - last).n - 1)
    # CPB regions are cut with the world-trade delay (same release)
    for r in REGIONS:
        lags[f"mv_{r}"] = lags["world_trade"]
    return lags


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


# ============================================================================ downloading
USER_AGENT = "quarterly-trade-forecast/1 (python-requests)"


def download_all(folder: Path) -> None:
    """Download every series in SOURCES into `folder` as <ID>.<ext>, and write
    manifest.json: URL, time of download, data vintage and sha256 of each file.
    Stops at the first failure: a forecast is never made with a missing series."""
    folder.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for sid, (kind, request) in SOURCES.items():
        try:
            url, content, vintage = FETCHERS[kind](request)
        except Exception as e:  # noqa: BLE001 - report the reason as it is
            sys.exit(f"Could not download {sid} ({kind}): {type(e).__name__}: {e}\n"
                     "Nothing was prepared. Fix the connection or the source and run again.")
        ext = "xlsx" if content.startswith(b"PK") else ("csv" if kind == "bis_csv" else "json")
        (folder / f"{sid}.{ext}").write_bytes(content)
        now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
        manifest[sid] = {"url": url, "retrieved_utc": now.isoformat(), "file": f"{sid}.{ext}",
                         "vintage": vintage or now.date().isoformat(),
                         "vintage_is": "release date stated by the source" if vintage else "download date",
                         "sha256": hashlib.sha256(content).hexdigest()}
        print(f"  downloaded {sid:<24} {len(content):>9,} bytes  vintage {manifest[sid]['vintage']}")
    C.write_json(manifest, folder / "manifest.json")


def read_downloads(folder: Path) -> tuple[dict, dict]:
    """Every saved file parsed into a table (period, value, and the source's own
    dimension columns), checked against the sha256 in manifest.json."""
    manifest = C.read_json(folder / "manifest.json")
    raw = {}
    for sid, (kind, _) in SOURCES.items():
        if sid not in manifest:
            sys.exit(f"{folder} has no {sid} (manifest.json)")
        content = (folder / manifest[sid]["file"]).read_bytes()
        if hashlib.sha256(content).hexdigest() != manifest[sid]["sha256"]:
            sys.exit(f"{folder / manifest[sid]['file']} differs from the file that was downloaded (sha256)")
        df = pd.DataFrame(PARSERS[kind](content))
        raw[sid] = df.dropna(subset=["period"]).sort_values("period").reset_index(drop=True)
    return raw, manifest


def http(method: str, url: str, **kwargs):
    """One HTTP request, retried on network errors and busy servers; fails on anything
    but HTTP 200."""
    import requests
    headers = {"User-Agent": USER_AGENT, **kwargs.pop("headers", {})}
    for attempt in range(3):
        try:
            r = requests.request(method, url, headers=headers, timeout=60, **kwargs)
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt * 2)
            continue
        if r.status_code in (429, 500, 502, 503, 504) and attempt < 2:
            time.sleep(2 ** attempt * 2)
            continue
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code} from {r.url}: {r.text[:300]!r}")
        return r


def iso_date(text) -> str | None:
    m = re.search(r"\d{4}-\d{2}-\d{2}", str(text or ""))
    return m.group(0) if m else None


def fetch_statfin(r):
    """POST a PxWeb query; the answer is JSON-stat 2.0 with an "updated" date."""
    url = STATFIN + r["path"]
    resp = http("POST", url, json={"query": r["query"], "response": {"format": "json-stat2"}})
    return url, resp.content, iso_date(json.loads(resp.content).get("updated"))


def fetch_tulli(r):
    """Customs states its update time as "25.11.2026 8.09.35"; like the research data
    layer, the download date is used as the vintage."""
    resp = http("GET", TULLI, params=r)
    return resp.url, resp.content, None


def fetch_cpb(r):
    """The World Trade Monitor spreadsheet changes name with every release: open the
    CPB page, follow the first link to the trade monitor, then the first .xlsx link."""
    resp = http("GET", r["page"])
    for pattern in r["hops"]:
        if resp.content.startswith(b"PK"):          # already the spreadsheet
            break
        html = resp.content.decode("utf-8", "replace")
        hrefs = [urljoin(resp.url, h.replace("&amp;", "&"))
                 for h in re.findall(r'href=["\']([^"\']+)["\']', html, re.I)]
        found = [h for h in hrefs if re.search(pattern, h, re.I)]
        if not found:
            raise RuntimeError(f"no link matching {pattern!r} on {resp.url}")
        resp = http("GET", found[0])
    if not resp.content.startswith(b"PK"):
        raise RuntimeError(f"expected the spreadsheet, got a page from {resp.url}")
    return resp.url, resp.content, None


def fetch_unido(r):
    """Ask the dataset for its list of months, then POST for all of them at once."""
    meta = json.loads(http("GET", UNIDO + "portal/dataset/getDataset/" + r["dataset"],
                           headers={"Accept": "application/json"}).content)
    months = [p for p in meta.get("periods", []) if re.match(r"^\d{4} M\d{2}$", str(p))]
    body = {"datasetId": meta.get("id"), "countryCode": r["countryCode"], "variableCode": r["variableCode"],
            "activityCodes": r["activityCodes"], "periods": months, "fullPrecision": True}
    url = UNIDO + "portal/dataset/getData"
    resp = http("POST", url, json=body, headers={"Accept": "application/json", "Content-Type": "application/json"})
    data = json.loads(resp.content)
    stated = next((data[k] for k in ("dat_ins", "lastUpdate", "updated", "dateUpdated")
                   if isinstance(data, dict) and data.get(k)), None)
    return url, resp.content, iso_date(stated)


def fetch_plain(r):
    resp = http("GET", r["url"], params=r.get("params"))
    return resp.url, resp.content, None


def fetch_eurostat(r):
    resp = http("GET", EUROSTAT + r["dataset"], params=r["params"])
    return resp.url, resp.content, iso_date(json.loads(resp.content).get("updated"))


FETCHERS = {"statfin": fetch_statfin, "tulli": fetch_tulli, "cpb": fetch_cpb, "unido": fetch_unido,
            "bis_csv": fetch_plain, "bis_weights": fetch_plain, "eurostat": fetch_eurostat}


# ============================================================================ reading the files
def parse_jsonstat(content: bytes) -> list[dict]:
    """JSON-stat 2.0: one row per cell, with the time dimension as "period"."""
    ds = json.loads(content) if isinstance(content, bytes) else content
    ids = ds["id"]
    codes = []
    for d in ids:
        index = ds["dimension"][d]["category"]["index"]
        codes.append(index if isinstance(index, list) else sorted(index, key=index.get))
    role = (ds.get("role") or {}).get("time")
    time_dim = role[0] if role else ("time" if "time" in ids else None)
    values = ds["value"]
    rows = []
    for flat, combo in enumerate(product(*codes)):
        v = values.get(str(flat)) if isinstance(values, dict) else values[flat]
        if v is None:
            continue
        dims = dict(zip(ids, combo))
        rows.append({"period": dims.pop(time_dim) if time_dim else None, "value": float(v), **dims})
    return rows


PERIOD = re.compile(r"^\d{4}(\d{2}|[QM]\d{1,2}|-\d{2})?$")


def parse_tulli(content: bytes) -> list[dict]:
    """Customs answers in JSON-stat 1.x ({"dataset": ...} with dimension.id/size):
    reshape to JSON-stat 2.0, finding the time dimension if it is not marked."""
    data = json.loads(content)
    if "dimension" in data:                      # a dataset at the top level
        ds = dict(data)
    elif "dataset" in data:
        ds = data["dataset"]
    else:                                         # a bundle {"<name>": dataset}
        ds = next(v for v in data.values() if isinstance(v, dict) and "dimension" in v)
    dim = ds["dimension"]
    if "id" in dim:
        ds = {**ds, "id": dim["id"], "size": dim["size"], "role": dim.get("role") or ds.get("role"),
              "dimension": {k: v for k, v in dim.items() if k not in ("id", "size", "role")}}
    for d in ds["id"]:
        cat = ds["dimension"][d].setdefault("category", {})
        if "index" not in cat:
            cat["index"] = list((cat.get("label") or {"": ""}).keys())
    if not (ds.get("role") or {}).get("time"):
        def cats(d):
            idx = ds["dimension"][d]["category"]["index"]
            return list(idx)
        guess = [d for d in ds["id"] if cats(d) and all(PERIOD.match(str(c)) for c in cats(d))]
        guess += [d for d in ds["id"] if any(h in d.lower() for h in ("time", "aika", "period", "month"))]
        if guess:
            ds["role"] = {**(ds.get("role") or {}), "time": [guess[0]]}
    return parse_jsonstat(ds)


def _excel_rows(content: bytes):
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    for ws in wb.worksheets:
        ws.reset_dimensions()          # the stored dimension can hide every row
        yield ws.title, [tuple(r) for r in ws.iter_rows(values_only=True)]


def parse_cpb(content: bytes) -> list[dict]:
    """In every sheet the row with the most month headers (2024m01 or a date) is the
    header; every row below with a CPB series code (e.g. tgz_w1_qnmi_sn) is a series."""
    code_rx = re.compile(r"^[a-z]{3}_[a-z0-9]{2}_[a-z]{4}_[a-z]{2}$")
    month_rx = re.compile(r"^\s*(\d{4})\s*[mM-]\s*(\d{1,2})\s*$")

    def month(h):
        if hasattr(h, "year") and hasattr(h, "month"):
            return f"{h.year:04d}-{h.month:02d}"
        m = month_rx.match(str(h)) if h is not None else None
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}" if m else None

    out = []
    for sheet, table in _excel_rows(content):
        header, cols = None, {}
        for i, row in enumerate(table[:60]):
            found = {j: p for j, c in enumerate(row) if (p := month(c))}
            if len(found) > len(cols):
                header, cols = i, found
        if header is None:
            continue
        first = min(cols)
        for row in table[header + 1:]:
            text = [str(c).strip() for c in row[:first] if isinstance(c, str) and c.strip()]
            code = next((t for t in text if code_rx.match(t)), "")
            label = " | ".join(t for t in text if t != code)
            if not (label or code):
                continue
            for j, p in cols.items():
                v = row[j] if j < len(row) else None
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    out.append({"period": p, "value": float(v), "sheet": sheet, "code": code, "label": label})
    return out


def parse_unido(content: bytes) -> list[dict]:
    """{"data": [{"p": "2005 M01", "a": "C", "v": 98.1}, ...]}: period, activity, value."""
    return [{"period": str(d["p"]), "value": float(d["v"]), "a": d["a"]}
            for d in json.loads(content)["data"] if d.get("v") is not None]


def parse_bis_csv(content: bytes) -> list[dict]:
    import csv
    rows = []
    for r in csv.DictReader(io.StringIO(content.decode("utf-8-sig"))):
        if r.get("OBS_VALUE", "") in ("", "NaN", None):
            continue
        rows.append({"period": r["TIME_PERIOD"], "value": float(r["OBS_VALUE"]),
                     **{k: v for k, v in r.items() if k not in ("TIME_PERIOD", "OBS_VALUE")}})
    return rows


def parse_bis_weights(content: bytes) -> list[dict]:
    """One sheet per trade period ("2020_2022"); under the "In the EER for" row each row
    is an economy (name, code) and each column a partner ("Weight on"), in per cent."""
    out = []
    for period, rows in _excel_rows(content):
        head = next((i for i, r in enumerate(rows[:20])
                     if r and isinstance(r[0], str) and r[0].strip().startswith("In the EER for")), None)
        if head is None:
            continue
        partners = {j: str(c).strip() for j, c in enumerate(rows[head])
                    if j >= 2 and isinstance(c, str) and c.strip() and c.strip() != "Total"}
        for r in rows[head + 1:]:
            if len(r) < 2 or not isinstance(r[1], str) or not r[1].strip():
                continue
            for j, partner in partners.items():
                v = r[j] if j < len(r) else None
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    out.append({"period": period, "value": float(v), "eer_for": r[1].strip(),
                                "eer_for_name": str(r[0]).strip(), "weight_on": partner})
    return out


PARSERS = {"statfin": parse_jsonstat, "tulli": parse_tulli, "cpb": parse_cpb, "unido": parse_unido,
           "bis_csv": parse_bis_csv, "bis_weights": parse_bis_weights, "eurostat": parse_jsonstat}


if __name__ == "__main__":
    main()
