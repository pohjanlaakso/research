"""Step 1 of 3: fetch the data and prepare the model inputs.

    python quarterly/step1_data.py              # download the latest data from the sources
    python quarterly/step1_data.py --pinned     # use the repository's verified data/raw/ files
    python quarterly/step1_data.py --origin 2026Q3

What it does, in order:

  1. Get every series listed in settings.toml [data], either downloaded now from its
     source (with the request recorded in data/series.toml) or from data/raw/.
  2. Tidy them into one quarterly and one monthly table of log levels.
  3. Pick the forecast origin T: the latest quarter with national accounts data.
  4. Keep only what was published by T's cut-off (end of the second month after T,
     minus each indicator's publication delay), and build the inputs of each model.
  5. Write quarterly_runs/<T>/data/: the files steps 2 and 3 read, and info.json, which
     records where every number came from.

Nothing in data/raw/, results/ or forecasts/ is changed.
"""
from __future__ import annotations

import argparse
import datetime as dt
import shutil
import sys
import tempfile
from pathlib import Path

import common as C  # sets the numerical environment before numpy is imported

import numpy as np
import pandas as pd

D = C.SETTINGS["data"]
REGIONS = list(C.SETTINGS["cpb_regions"])          # CPB region codes, in a fixed order
PARTNERS = ["deu", "swe", "usa", "nld", "chn", "nor", "pol", "gbr"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pinned", action="store_true",
                    help="use the verified files in data/raw/ instead of downloading")
    ap.add_argument("--origin", help="forecast as if at this quarter, e.g. 2026Q3 (default: latest)")
    a = ap.parse_args()

    # 1. Get the series
    series_ids = all_series_ids()
    if a.pinned:
        raw, sources = load_pinned(series_ids)
        downloads = None
    else:
        downloads = Path(tempfile.mkdtemp(prefix="quarterly_download_"))
        raw, sources = download(series_ids, downloads)

    # 2. Tidy
    quarterly = national_accounts(raw)
    monthly, source_of = monthly_indicators(raw)
    lags = release_lags(monthly, source_of, sources)
    region_weights = cpb_region_weights(raw[D["trade_weights"]])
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
    if downloads is not None:
        if (folder / "downloads").exists():
            shutil.rmtree(folder / "downloads")
        shutil.move(str(downloads), folder / "downloads")
        for s in sources.values():
            s["file"] = str(Path(s["file"]).relative_to(downloads))
    C.write_json({
        "origin": str(origin),
        "cutoff_month": str(C.cutoff_month(origin)),
        "data": "data/raw/ (pinned vintages)" if a.pinned else "downloaded " + dt.date.today().isoformat(),
        "series": sources,
        "release_lag_months": lags,
        "bvar": bvar_notes,
    }, out / "info.json")
    print(f"BVAR data: {bvar.index[0]} to {bvar.index[-1]}, {bvar.shape[1]} variables")
    for col, n in bvar_notes["edge_filled_quarters"].items():
        print(f"  {col}: last {n} quarter(s) not yet published, extended by an AR(1) on its changes")
    print(f"DFM data: monthly to {dfm_monthly.dropna(how='all').index[-1]}, quarterly to {dfm_quarterly.index[-1]}")
    print(f"wrote {out}")


# ============================================================================ 1. get the series
def all_series_ids() -> list[str]:
    ids = []
    for v in D.values():
        if isinstance(v, str) and v.isupper():
            ids.append(v)
        elif isinstance(v, list):
            ids += v
    return ids


def load_pinned(ids: list[str]) -> tuple[dict, dict]:
    """The verified vintage of each series in data/raw/ (checksums checked)."""
    import datalayer
    raw, sources = {}, {}
    for sid in ids:
        df = datalayer.load(sid)
        raw[sid] = df
        sources[sid] = {"vintage": df.attrs["vintage"], "sha256": df.attrs["sha256"], "file": df.attrs["path"]}
    return raw, sources


def download(ids: list[str], folder: Path) -> tuple[dict, dict]:
    """Download each series from its source into `folder`, with the request and parser
    of the repository's data layer (datalayer/sources/). Stops at the first failure:
    a forecast is never made with a missing or substituted series."""
    from datalayer.fetch import fetch_one
    from datalayer.load import frame
    from datalayer.registry import load_registry
    registry = load_registry()
    raw, sources = {}, {}
    for sid in ids:
        series = registry[sid]
        result = fetch_one(series, dest_root=folder, log=False)
        print(f"  {result['status']:<8} {sid:<24} {result.get('periods', '')}")
        if result["status"] != "OK":
            sys.exit(f"Could not download {sid} from {result.get('url')}: {result.get('detail')}\n"
                     "Fix the connection or the source and run again (or use --pinned).")
        path = next(p for p in (folder / "data" / "incoming" / series.source / sid).iterdir()
                    if not p.name.endswith(".meta.json"))
        raw[sid] = frame(series, path, result["vintage"], result["sha256"], folder)
        sources[sid] = {"vintage": result["vintage"], "sha256": result["sha256"], "file": str(path),
                        "url": result["url"]}
    return raw, sources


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
    exp, imp, dem = D["national_accounts"]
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
    old, new = (raw[s] for s in D["customs"])
    for flow, name in (("2", "cust_x"), ("1", "cust_m")):        # Customs: 2 = exports, 1 = imports
        h = _monthly(old, **{"Classification of Products SITC1": "0-9", "Flow": flow})
        n = _monthly(new, **{"Classification of Products SITC1": "0-9", "Flow": flow})
        m[name] = pd.concat([h[h.index < n.index.min()], n])      # old table until the new one starts
        source[name] = D["customs"][1]
    prices = raw[D["trade_prices"]]
    m["price_x"] = _monthly(prices, thi_hinkasind_1_20180101="4")    # export price index
    m["price_m"] = _monthly(prices, thi_hinkasind_1_20180101="5")    # import price index
    source["price_x"] = source["price_m"] = D["trade_prices"]
    cpb = raw[D["world_trade"]]
    m["world_trade"] = _monthly(cpb, code="tgz_w1_qnmi_sn")          # world trade volume
    m["ea_imports"] = _monthly(cpb, code="mgz_e6_qnmi_sn")           # euro area import volume
    for r in REGIONS:                                                # import volume of each region
        m[f"mv_{r}"] = _monthly(cpb, code=f"mgz_{r}_qnmi_sn")
    for name in ["world_trade", "ea_imports"] + [f"mv_{r}" for r in REGIONS]:
        source[name] = D["world_trade"]
    for sid in D["industrial_production"]:                           # manufacturing production
        name = "ip_" + sid[:3].lower()                               # ip_fin, ip_deu, ...
        m[name] = _monthly(raw[sid], a="C")
        source[name] = sid
    m["reer"] = _monthly(raw[D["real_exchange_rate"]], EER_TYPE="R", EER_BASKET="B")
    source["reer"] = D["real_exchange_rate"]
    m = np.log(pd.DataFrame(m))
    return m[m.index >= pd.Period("1990-01", freq="M")], source


def release_lags(monthly: pd.DataFrame, source_of: dict, sources: dict) -> dict[str, int]:
    """Publication delay of each monthly series, in months: how many months before its
    vintage (download or release date) its last observation ends, minus one. Used to cut
    each series at the origin's cut-off as if it had been published on its usual delay."""
    lags = {}
    for col in monthly.columns:
        vintage = pd.Period(sources[source_of[col]]["vintage"][:7], freq="M")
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
    imports, total = (raw[s] for s in D["input_output"])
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
    io_year, shares = latest_available(import_shares, origin, D["input_output_publication_lag_years"])
    parts = ["c_priv", "c_pub", "gfcf", "x_vol"]
    q["d_imp"] = np.log(pd.DataFrame({k: np.exp(q[k]) * shares[k] for k in parts}).sum(axis=1, min_count=len(parts)))
    q["rel_pm"] = q["m_p"] - q["dd_p"]

    q = q.loc[C.quarter(C.SETTINGS["bvar"]["estimation_start"]):]

    # foreign demand: CPB regional import volumes (2021 = 100) weighted by Finland's trade weights
    w_year, (weights, dropped) = latest_available(region_weights, origin, D["weights_publication_lag_years"])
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
