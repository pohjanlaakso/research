"""Round four: the variable screen of the BVAR (forecasting/competition/settings_r4.toml,
approved by Tatu 2026-12-15). Every candidate of the doc's long-list is tested in a fixed
order against the current incumbent, starting from B1-CPB-L2; an accepted challenger
becomes the incumbent for the later tests.

Each model is round three's `bvar()` (Minnesota + sum-of-coefficients + single-unit-root
prior, hyperparameters by maximum marginal likelihood, pandemic scaling) on a list of
variables. Variables known to round three are built by `round3.variables`; the new ones
here are built from `at_origin` data or from series published by the origin's cut-off
(release lag from the pinned vintage, as data.py), so the leakage rules are those of
round three.

    python forecasts/competition/r4_run.py <block>     # backtest + sequential decisions
    python forecasts/competition/r4_block<k>.py        # records results from the CSVs
"""
from __future__ import annotations

import json
import math
import sys
import tomllib
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

import datalayer
from forecasting.competition import models as M
from forecasting.competition import round3 as R
from forecasting.competition.data import (BIS_PUBLICATION_LAG, _month, _quarterly_mean,
                                          _vintage_month, at_origin, cutoff)

ROOT = Path(__file__).resolve().parents[2]
SETTINGS = ROOT / "forecasting" / "competition" / "settings_r4.toml"
OUT = ROOT / "forecasts" / "competition" / "r4"
TARGETS = R.TARGETS
GROUPS = {"nowcast": [1, 2], "short": [3, 4, 5], "medium": list(range(6, 14))}
START_INCUMBENT = "B1-CPB-L2"
R3_NAMES = set(R.B1_VARS) | {"fdem_cpb", "tot", "cxd", "cmd", "energy", "commod", "exr", "yed"}
NEW_NAMES = {"rpx", "fdem_dest", "eob", "cvx", "cvm", "price_x", "price_m", "metals", "logs", "orders",
             "turnover_nd", "cli", "psurv", "fdem_ea", "fdem_rw", "gfcf", "neer", "gas", "serv"}
MIN_START = pd.Period("2005Q1", freq="Q")

# ISO 3166 alpha-2 -> alpha-3 for the members of the CPB regions (settings_r3.toml), from
# pycountry; IMF IMTS names counterparts by alpha-3.
ISO3 = {'AT': 'AUT', 'BE': 'BEL', 'HR': 'HRV', 'CY': 'CYP', 'EE': 'EST', 'FR': 'FRA', 'DE': 'DEU',
        'GR': 'GRC', 'IE': 'IRL', 'IT': 'ITA', 'LV': 'LVA', 'LT': 'LTU', 'LU': 'LUX', 'MT': 'MLT',
        'NL': 'NLD', 'PT': 'PRT', 'SK': 'SVK', 'SI': 'SVN', 'ES': 'ESP', 'US': 'USA', 'GB': 'GBR',
        'JP': 'JPN', 'CN': 'CHN', 'HK': 'HKG', 'KR': 'KOR', 'SG': 'SGP', 'TW': 'TWN', 'AU': 'AUS',
        'BG': 'BGR', 'CA': 'CAN', 'CZ': 'CZE', 'DK': 'DNK', 'HU': 'HUN', 'IS': 'ISL', 'MK': 'MKD',
        'ME': 'MNE', 'NZ': 'NZL', 'NO': 'NOR', 'PL': 'POL', 'RO': 'ROU', 'RS': 'SRB', 'SE': 'SWE',
        'CH': 'CHE', 'TR': 'TUR', 'IN': 'IND', 'ID': 'IDN', 'MY': 'MYS', 'PK': 'PAK', 'PH': 'PHL',
        'TH': 'THA', 'AM': 'ARM', 'BY': 'BLR', 'KZ': 'KAZ', 'RU': 'RUS', 'UA': 'UKR', 'AR': 'ARG',
        'BR': 'BRA', 'CL': 'CHL', 'CO': 'COL', 'EC': 'ECU', 'MX': 'MEX', 'PE': 'PER', 'TT': 'TTO',
        'UY': 'URY', 'VE': 'VEN', 'DZ': 'DZA', 'AO': 'AGO', 'EG': 'EGY', 'GA': 'GAB', 'IR': 'IRN',
        'IQ': 'IRQ', 'IL': 'ISR', 'JO': 'JOR', 'KW': 'KWT', 'LY': 'LBY', 'MA': 'MAR', 'NG': 'NGA',
        'OM': 'OMN', 'QA': 'QAT', 'SA': 'SAU', 'ZA': 'ZAF', 'SY': 'SYR', 'TN': 'TUN', 'AE': 'ARE'}


def settings() -> dict:
    return tomllib.loads(SETTINGS.read_text())


def block_tests(block: int) -> list[dict]:
    if block == 1:
        return settings()["block1"]
    f = ROOT / "forecasting" / "competition" / f"settings_r4_b{block}.toml"
    return tomllib.loads(f.read_text())[f"block{block}"]


# ----------------------------------------------------------------------------- new variables
def _lag(sid: str, s: pd.Series) -> int:
    return max(0, (_vintage_month(sid) - s.dropna().index.max()).n - 1)


@lru_cache(maxsize=1)
def _eob_monthly() -> tuple[pd.Series, int]:
    d = datalayer.load("FI_EUROSTAT_BS_INDUSTRY_M")
    d = d[(d["indic"] == "BS-IEOB") & (d["s_adj"] == "SA")]
    s = pd.Series(d["value"].to_numpy(float), index=[_month(p) for p in d["period"]])
    s = s.groupby(level=0).last().sort_index()
    return s, _lag("FI_EUROSTAT_BS_INDUSTRY_M", s)


@lru_cache(maxsize=1)
def _dest_weights() -> dict[int, tuple[dict, dict]]:
    """Finland's goods exports by CPB region (IMF IMTS), shares per year, and the region
    members with no IMTS entry that year. Exports to partners outside the CPB regions are
    excluded before the shares are taken, as B1-CPB drops BIS partners in no region."""
    d = datalayer.load("FI_IMF_IMTS_EXP_BY_PARTNER_A")
    d = d[d["INDICATOR"] == "XG_FOB_USD"]
    c = R.S3["models"]["B1-CPB"]
    of = {ISO3[iso]: r for r in R.REGIONS for iso in c[f"region_{r}"]}
    out = {}
    for y, g in d.groupby(d["period"].astype(int)):
        v = g.groupby("COUNTERPART_COUNTRY")["value"].sum().astype(float)
        reg = {r: 0.0 for r in R.REGIONS}
        for iso, x in v.items():
            if iso in of:
                reg[of[iso]] += x
        tot = sum(reg.values())
        if tot > 0:
            out[int(y)] = ({r: x / tot for r, x in reg.items()},
                           sorted(set(of) - set(v.index)))
    return out


@lru_cache(maxsize=None)
def _monthly_series(sid: str, items: tuple, log: bool) -> tuple[pd.Series, int]:
    """A monthly series of a pinned table selected by (column, value) pairs, and its
    release lag in months (data.py convention)."""
    d = datalayer.load(sid)
    for k, v in items:
        d = d[d[k].astype(str) == v]
    s = pd.Series(d["value"].to_numpy(float), index=[_month(p) for p in d["period"]])
    s = s.groupby(level=0).last().sort_index()
    if log:
        s = np.log(s)
    return s, _lag(sid, s)


def _published_q(sid: str, items: tuple, log: bool, T: pd.Period) -> pd.Series:
    s, lag = _monthly_series(sid, items, log)
    return _quarterly_mean(s[s.index <= cutoff(T) - 1 - lag])


CLI = {"DEU": "DEU", "USA": "USA", "GBR": "GBR", "CHN": "CHN"}          # partner -> REF_AREA
SURV = {"DEU": "DE", "SWE": "SE", "NLD": "NL", "POL": "PL"}             # partner -> geo


def _partner_weights(full, T: pd.Period, members) -> dict:
    from forecasting.competition.data import PARTNERS
    years = [y for y in full.bis if y + BIS_PUBLICATION_LAG <= T.year]
    w = full.bis[max(years)] if years else {p: 1 / len(PARTNERS) for p in PARTNERS}
    tot = sum(w[m] for m in members)
    return {m: w[m] / tot for m in members}


@lru_cache(maxsize=1)
def _services_raw() -> tuple[pd.Series, int]:
    d = datalayer.load("FI_WTO_SERV_EXP_Q")
    d = d[d["ProductOrSectorCode"] == "S"]
    s = pd.Series(d["value"].to_numpy(float),
                  index=pd.PeriodIndex([str(p).replace("-", "") for p in d["period"]], freq="Q"))
    s = np.log(s.groupby(level=0).last().sort_index())
    lag = max(0, (_vintage_month("FI_WTO_SERV_EXP_Q") - s.index.max().asfreq("M", "end")).n - 1)
    return s, lag


def _services(T: pd.Period, start) -> pd.Series:
    """Services exports in euros, quarters published by T's cut-off, STL (period 4) per origin."""
    from statsmodels.tsa.seasonal import STL
    s, lag = _services_raw()
    s = s[[q.asfreq("M", "end") + lag <= cutoff(T) - 1 for q in s.index]]
    if start is not None:
        s = s[s.index >= start]
    x = pd.Series(s.to_numpy(), index=s.index.to_timestamp())
    s = s - STL(x, period=4, robust=True).fit().seasonal.to_numpy()
    return s - R._eurusd_quarterly(T).reindex(s.index)


def dest_weights(T: pd.Period) -> tuple[dict, list]:
    w = _dest_weights()
    years = [y for y in w if y + BIS_PUBLICATION_LAG <= T.year]
    return w[max(years)] if years else ({r: 1 / len(R.REGIONS) for r in R.REGIONS}, [])


def _fdem_dest(full, T: pd.Period) -> pd.Series:
    m = R.extra_data()["m"]
    c = cutoff(T) - 1 - R._lag_of(full)
    w, _ = dest_weights(T)
    q = pd.DataFrame({r: _quarterly_mean(m[f"mv_{r}"][m.index <= c]) for r in R.REGIONS}).dropna()
    return np.log((np.exp(q) * pd.Series(w)).sum(axis=1)) - np.log(100.0)


def variables(full, T: pd.Period, start: pd.Period | None, names: list[str]) -> pd.DataFrame:
    """Quarterly variables of a round-four model, published by T's cut-off, inside the window,
    tails filled to T as round three does."""
    base = [n for n in names if n in R3_NAMES]
    need = set(names) - set(base)
    if not need <= NEW_NAMES:
        raise KeyError(f"unknown variables: {sorted(need - NEW_NAMES)}")
    extra_r3 = ["x_p", "cxd"] if "rpx" in need else []
    q = R.variables(full, T, start, list(dict.fromkeys(base + extra_r3)))
    o = None
    new = {}
    if "rpx" in need:
        new["rpx"] = q["x_p"] - q["cxd"]
    if "fdem_dest" in need:
        new["fdem_dest"] = _fdem_dest(full, T)
    if "eob" in need:
        s, lag = _eob_monthly()
        new["eob"] = _quarterly_mean(s[s.index <= cutoff(T) - 1 - lag])
    if "serv" in need:
        new["serv"] = _services(T, start)
    if "neer" in need:
        new["neer"] = _published_q("FI_BIS_EER_M", (("EER_TYPE", "N"), ("EER_BASKET", "B")), True, T)
    if need & {"cvx", "cvm", "price_x", "price_m", "gfcf"}:
        o = at_origin(full, T, start)
        if "cvx" in need:
            new["cvx"] = o.q["cust_x"] - o.q["price_x"]
        if "cvm" in need:
            new["cvm"] = o.q["cust_m"] - o.q["price_m"]
        for c in ("price_x", "price_m", "gfcf"):
            if c in need:
                new[c] = o.q[c]
    if need & {"metals", "logs", "gas"}:
        exr = R._eurusd_quarterly(T)
        for name, code in (("metals", "PMETA"), ("logs", "PLOGSK"), ("gas", "PNGASEU")):
            if name in need:
                new[name] = _published_q("WORLD_IMF_COMMODITY_INDEX_M", (("INDICATOR", code),), True, T) - exr
    if "orders" in need:
        new["orders"] = _published_q("FI_STATFIN_NEW_ORDERS_M", (("toimiala_17_20220818", "C"),
                                     ("contentscode", "teul-Kausitasoitettu")), True, T)
    if "turnover_nd" in need:
        new["turnover_nd"] = _published_q("FI_EUROSTAT_TURNOVER_NDOM_M", (("nace_r2", "B_C"), ("s_adj", "SCA")), True, T)
    if "cli" in need:
        w = _partner_weights(full, T, CLI)
        parts = pd.DataFrame({p: _published_q("PARTNERS_OECD_CLI_M", (("REF_AREA", a), ("MEASURE", "LI"),
                                                                    ("ADJUSTMENT", "AA")), True, T)
                              for p, a in CLI.items()}).dropna()
        new["cli"] = (parts * pd.Series(w)).sum(axis=1)
    if "psurv" in need:
        w = _partner_weights(full, T, SURV)
        parts = pd.DataFrame({p: _published_q("PARTNERS_EUROSTAT_BS_INDUSTRY_M", (("geo", g), ("indic", "BS-ICI"),
                                                                                ("s_adj", "SA")), False, T)
                              for p, g in SURV.items()}).dropna()
        new["psurv"] = (parts * pd.Series(w)).sum(axis=1)
    if need & {"fdem_ea", "fdem_rw"}:
        m = R.extra_data()["m"]
        c = cutoff(T) - 1 - R._lag_of(full)
        w, _ = R.region_weights(T)
        reg = pd.DataFrame({r: _quarterly_mean(m[f"mv_{r}"][m.index <= c]) for r in R.REGIONS}).dropna()
        rest = {r: w[r] / (1 - w["e6"]) for r in R.REGIONS if r != "e6"}
        new["fdem_ea"] = reg["e6"] - np.log(100.0)
        new["fdem_rw"] = np.log((np.exp(reg[list(rest)]) * pd.Series(rest)).sum(axis=1)) - np.log(100.0)
    q = q.copy()
    for k, v in new.items():
        q[k] = v.reindex(q.index)
    if start is not None:
        q = q.loc[start:]
    q = M.fill_edge(q, sorted(new), T)
    return q[names].loc[:T]


# ----------------------------------------------------------------------------- specs
def start_spec() -> dict:
    return {"vars": [v if v != "fdem" else "fdem_cpb" for v in R.B1_VARS], "prior": "b1", "p": 2,
            "start": "2000Q1"}


def apply_change(spec: dict, test: dict) -> dict | None:
    """The challenger's spec for a test, or None when it is untestable or spanned."""
    if "untestable" in test:
        return None
    v = list(spec["vars"])
    tid = test["id"]
    table = {
        "S0": ("drop", "world_trade"), "R1": ("drop", "rel_pm"), "R2": ("drop", "ip_fin"),
        "V01": ("swap", "q_comp", "rpx"), "V02": ("add", "energy"), "V03": ("add", "cxd"),
        "V04": ("swap", "fdem_cpb", "fdem_dest"), "V05": ("add", "eob"), "V06": ("add", "cvx"),
        "V07": ("add", "cvm"), "V08": ("add", "price_x"), "V09": ("add", "price_m"),
        "V11": ("add", "commod"), "V12": ("add", "metals"), "V13": ("add", "logs"), "V14": ("add", "yed"),
        "V15": ("add", "cmd"), "V16": ("add", "orders"), "V17": ("add", "turnover_nd"), "V18": ("add", "cli"),
        "V19": ("add", "psurv"), "V20": ("swap2", "fdem_cpb", "fdem_ea", "fdem_rw"),
        "V22": ("add", "gfcf"), "V27": ("pulses",), "V29": ("add", "fdem"), "V30": ("add", "neer"),
        "V31": ("add", "exr"), "V32": ("add", "gas"), "V45": ("trend",), "V48": ("add", "serv"),
    }
    op = table[tid]
    if op[0] == "trend":
        return None if spec.get("trend") else {**spec, "trend": True}
    if op[0] == "pulses":
        if spec.get("pulses"):
            return None
        return {**spec, "pulses": ["2020Q1", "2020Q2", "2020Q3"], "no_scaling": True}
    if op[0] == "drop":
        if op[1] not in v:
            return None
        v.remove(op[1])
    elif op[0] == "add":
        if op[1] in v:
            return None
        if op[1] == "cxd" and "rpx" in v and "x_p" in v:
            return None                      # spanned: cxd = x_p - rpx
        v.append(op[1])
    else:
        if op[1] not in v:
            return None
        i = v.index(op[1])
        v[i:i + 1] = list(op[2:])
    return {**spec, "vars": v}


def why_not_run(spec: dict, test: dict) -> str:
    if "untestable" in test:
        return "untestable: " + test["untestable"]
    return "already contained or not applicable to the incumbent (settings_r4.toml [protocol] spanned)"


def first_observed(names: list[str]) -> pd.Period:
    """First quarter in which every variable is observed, at the last origin, expanding window."""
    from forecasting.competition.backtest import origins
    from forecasting.competition.data import full_data
    full = full_data()
    T = origins(full)[-1]
    Z = variables(full, T, None, names).dropna()
    return Z.index.min()


# ----------------------------------------------------------------------------- backtest
COLS = ["origin", "window", "target", "model", "step", "period", "log_forecast", "q10", "q90"]


def origin_forecast(full, T: pd.Period, window: str, model: str, spec: dict) -> tuple[list[tuple], dict]:
    from forecasting.competition.backtest import _start
    start = _start(window, T)
    s0 = pd.Period(spec["start"], freq="Q")
    start = s0 if start is None or start < s0 else start
    names = spec["vars"]
    Z = variables(full, T, start, names)
    Z = M._contiguous_to_T(Z.dropna(), T, model)
    paths, info = R.bvar(Z, T, spec)
    rows = []
    for tgt, (med, lo, hi) in R.target_paths(paths, names).items():
        for s in range(1, M.H + 1):
            rows.append((str(T), window, tgt, model, s, str(T + s), float(med[s - 1]),
                         float(lo[s - 1]), float(hi[s - 1])))
    info["first"] = str(Z.index.min())
    return rows, info


def _one(args):
    T, window, model, spec = args
    import warnings
    warnings.simplefilter("ignore")
    from forecasting.competition.data import full_data
    return T, *origin_forecast(full_data(), T, window, model, spec)


def backtest(model: str, spec: dict, window: str, workers: int = 4) -> pd.DataFrame:
    from concurrent.futures import ProcessPoolExecutor
    from forecasting.competition.backtest import library_versions, origins
    from forecasting.competition.data import full_data
    full = full_data()
    rows, infos = [], {}
    with ProcessPoolExecutor(workers) as ex:
        for T, r, info in ex.map(_one, [(T, window, model, spec) for T in origins(full)]):
            rows += r
            infos[str(T)] = info
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{model}_{window}.csv"
    df = pd.DataFrame(rows, columns=COLS).sort_values(["target", "origin", "step"])
    df.to_csv(f, index=False, float_format="%.17g")
    df = pd.read_csv(f)
    fails = sum(not v["opt_success"] for v in infos.values())
    f.with_suffix(".meta.toml").write_text(
        f'[sum_log_forecast]\n"{model}" = {float(df["log_forecast"].sum())!r}\n'
        f"\n[optimiser]\nfailed = {fails}\n\n[spec]\nvars = {json.dumps(spec['vars'])}\np = {spec['p']}\n"
        f'start = "{spec["start"]}"\npulses = {json.dumps(spec.get("pulses", []))}\ntrend = {json.dumps(bool(spec.get("trend")))}\nno_scaling = {json.dumps(bool(spec.get("no_scaling")))}\nprior = "{spec.get("prior", "b1")}"\nfirst_quarter = "{min(i["first"] for i in infos.values())}"\n'
        + "\n[libraries]\n" + "".join(f'"{k}" = "{v}"\n' for k, v in library_versions().items()))
    (f.with_suffix(".hyper.json")).write_text(json.dumps(infos, indent=1, default=float))
    return df


def spec_matches(model: str, window: str, spec: dict) -> bool:
    """True if a challenger's backtest file was made for this spec (variables, lags, start)."""
    meta = tomllib.loads((OUT / f"{model}_{window}.meta.toml").read_text())["spec"]
    return (meta["vars"] == spec["vars"] and meta["p"] == spec["p"] and meta["start"] == spec["start"]
            and meta.get("pulses", []) == spec.get("pulses", []) and meta.get("trend", False) == bool(spec.get("trend"))
            # files written before these keys were stored: no_scaling was set exactly when pulses were
            and meta.get("no_scaling", bool(meta.get("pulses"))) == bool(spec.get("no_scaling"))
            and meta.get("prior", "b1") == spec.get("prior", "b1"))


def load(model: str, window: str) -> pd.DataFrame:
    """A model's backtest file, check-summed; the start incumbent comes from round three b."""
    if model == START_INCUMBENT:
        bt = R._checked(ROOT / "forecasts" / "competition" / f"r3b_{window}.csv")
        return bt[bt["model"] == model].copy()
    if model in ("B1", "B1-CPB", "BENCH"):
        bt = R._checked(ROOT / "forecasts" / "competition" / f"r3_{window}.csv")
        return bt[bt["model"] == model].copy()
    return R._checked(OUT / f"{model}_{window}.csv")


# ----------------------------------------------------------------------------- scoring + rule
def scored(models: list[str], window: str, full) -> pd.DataFrame:
    from forecasting.competition.backtest import _start
    from forecasting.models import mase_scale
    bt = pd.concat([load(m, window) for m in models], ignore_index=True)
    bt["origin"] = pd.PeriodIndex(bt["origin"], freq="Q")
    bt["period"] = pd.PeriodIndex(bt["period"], freq="Q")
    out = []
    for tgt, col in TARGETS.items():
        lvl = np.exp(full.q[col].dropna())
        d = bt[bt["target"] == tgt].copy()
        d["outcome"] = d["period"].map(lambda p: lvl.get(p, np.nan))
        scales = {T: mase_scale(lvl.loc[_start(window, T):T]) for T in d["origin"].unique()}
        d["scale"] = d["origin"].map(scales)
        d["loss"] = (d["outcome"] - np.exp(d["log_forecast"])).abs() / d["scale"]
        out.append(d)
    return pd.concat(out, ignore_index=True)


def decision_sample(sc: pd.DataFrame) -> pd.DataFrame:
    a, b = settings()["protocol"]["decision_origins"]
    return sc[(sc["origin"] >= pd.Period(a, freq="Q")) & (sc["origin"] <= pd.Period(b, freq="Q"))]


def common(d: pd.DataFrame) -> pd.DataFrame:
    """Rows of `d` (non-missing losses) whose (target, origin, step) every model in `d` has,
    so MASE ratios compare the models on one sample."""
    d = d[d["loss"].notna()]
    k = ["target", "origin", "step"]
    n = d.groupby(k)["model"].transform("nunique")
    return d[n == d["model"].nunique()]


def series_ids(tests: list[str]) -> list[str]:
    """Pinned series read by the start incumbent plus the round-four tests named (make_hypotheses_r4.SERIES)."""
    from forecasting.competition.report import INPUTS
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from make_hypotheses_r4 import SERIES
    return sorted({*INPUTS, "WORLD_CPB_WTM_M", *(s for t in tests for s in [*SERIES.get(t, []), *ALSO_READS.get(t, [])])})


# series a variable reads beyond make_hypotheses_r4.SERIES (frozen with the registration):
# euro conversion and the commodity index, for complete provenance of recorded figures
ALSO_READS = {"V31": ["EA_EUROSTAT_EURUSD_M"], "V32": ["EA_EUROSTAT_EURUSD_M", "WORLD_IMF_COMMODITY_INDEX_M"],
              "V48": ["EA_EUROSTAT_EURUSD_M"]}


def accepted_until(log: list[dict], entry: dict | None = None) -> list[str]:
    """Ids of the accepted tests before `entry` (all accepted if None)."""
    out = []
    for e in log:
        if e is entry:
            break
        if e.get("accepted"):
            out.append(e["id"])
    return out


def holm12(ps: dict, holm) -> dict:
    """Holm adjustment within the registered family of twelve; missing cells count as p = 1."""
    return holm({**ps, **{f"missing{i}": 1.0 for i in range(12 - len(ps))}})


def ratios(sc: pd.DataFrame, chal: str, inc: str) -> dict:
    """MASE ratio challenger / incumbent per (target, group), on the origins of `sc` where
    both have the outcome."""
    out = {}
    for tgt in TARGETS:
        for g, steps in GROUPS.items():
            d = common(sc[(sc["target"] == tgt) & sc["step"].isin(steps) & sc["model"].isin([chal, inc])])
            mase = d.groupby("model")["loss"].mean()
            out[(tgt, g)] = float(mase[chal] / mase[inc])
    return out


def accept(r: dict, aimed) -> tuple[bool, dict]:
    tg = list(TARGETS) if aimed == "all" else list(aimed)
    gm = {g: float(np.exp(np.mean([math.log(r[(t, g)]) for t in tg]))) for g in GROUPS}
    wins = sum(v < 1 for v in gm.values())
    worst = max(r.values())
    return (wins >= 2 and worst <= 1.05), {"geo_mean": gm, "groups_below_1": wins, "worst_cell": worst}


def decide_block(block: int, window: str = "expanding", run: bool = False, verbose: bool = False) -> list[dict]:
    """Walk the tests of blocks 1..block in order, from the start incumbent. With run=True,
    backtest each challenger (both windows) whose files are missing; otherwise only read."""
    from forecasting.competition.data import full_data
    full = full_data()
    inc, spec = START_INCUMBENT, start_spec()
    log = []
    for b in range(1, block + 1):
        for t in block_tests(b):
            chal_spec = apply_change(spec, t)
            entry = {"block": b, "id": t["id"], "rank": t["rank"], "change": t["change"], "incumbent": inc}
            if chal_spec is None:
                entry.update(run=False, reason=why_not_run(spec, t), accepted=False)
                log.append(entry)
                continue
            first = first_observed(chal_spec["vars"])
            if first > MIN_START:
                entry.update(run=False, accepted=False,
                             reason=f"untestable: its variables are observed only from {first} (after {MIN_START})")
                log.append(entry)
                continue
            model = f"R4-{t['id']}"
            for w in ("expanding", "rolling"):
                stale = (OUT / f"{model}_{w}.csv").exists() and not spec_matches(model, w, chal_spec)
                if stale and not run:
                    raise SystemExit(f"{model}_{w}: the file was made for another spec; rerun r4_run.py")
            if run:
                for w in ("expanding", "rolling"):
                    f = OUT / f"{model}_{w}.csv"
                    if not f.exists() or not spec_matches(model, w, chal_spec):
                        if verbose:
                            print("backtest", model, w, chal_spec["vars"], flush=True)
                        backtest(model, chal_spec, w)
            sc = decision_sample(scored([model, inc], window, full))
            r = ratios(sc, model, inc)
            ok, info = accept(r, t["aimed"])
            entry.update(run=True, model=model, vars=chal_spec["vars"], first_quarter=str(first),
                         ratios={f"{k[0]}.{k[1]}": v for k, v in r.items()}, accepted=ok, **info)
            log.append(entry)
            if verbose:
                print(t["id"], "accepted" if ok else "rejected", info, flush=True)
            if ok:
                inc, spec = model, chal_spec
    return log


# ----------------------------------------------------------------------------- records
def report_block(block: int, produced_by: str) -> dict:
    """Records comp.r4.<id>.*: per run test, the expanding-window ratios on the decision
    origins with the rule's inputs and decision, the rolling-window ratios (robustness), and
    the registered DM-HLN tests Holm-adjusted within each test's family of twelve. Tests of
    earlier blocks are recorded by their own block's script."""
    from datalayer import record
    from forecasting.competition.data import full_data
    from forecasting.competition.evaluate import FIT_RTOL, compare
    sys.path.insert(0, str(ROOT / "scripts"))
    from family_pvalues import holm
    full = full_data()
    log = decide_block(block)
    alpha = tomllib.loads((ROOT / "forecasting" / "competition" / "settings.toml").read_text())["test"]["alpha"]
    a, b = settings()["protocol"]["decision_origins"]
    res = {}
    sids = series_ids(accepted_until(log))

    def rec(key, val, transform, units, rtol=FIT_RTOL, per=f"decision origins {a}-{b}"):
        rid = f"comp.r4.{key}"
        record(rid, float(val), series_id=sids, units=units, transform=transform,
               period=per, produced_by=produced_by, kind="model", rtol=rtol)
        res[rid] = float(val)

    for e in log:
        if e["block"] != block:
            continue
        tid = e["id"]
        sids = series_ids([*accepted_until(log, e), tid])
        rec(f"{tid}.run", int(e["run"]), "1 if the challenger was run, 0 if untestable or already contained", "flag", rtol=None)
        if not e["run"]:
            continue
        rec(f"{tid}.accepted", int(e["accepted"]), "1 if the acceptance rule of settings_r4.toml kept the change", "flag", rtol=None)
        for k, v in e["ratios"].items():
            rec(f"{tid}.expanding.{k}.ratio", v, "MASE of the challenger / MASE of the incumbent at this test", "ratio")
        for g, v in e["geo_mean"].items():
            rec(f"{tid}.expanding.aimed.{g}.geo_mean", v, "geometric mean of the ratio over the aimed targets", "ratio")
        rec(f"{tid}.expanding.worst_cell", e["worst_cell"], "largest ratio over the twelve target and group cells", "ratio")
        sc_r = decision_sample(scored([e["model"], e["incumbent"]], "rolling", full))
        for (tgt, g), v in ratios(sc_r, e["model"], e["incumbent"]).items():
            rec(f"{tid}.rolling.{tgt}.{g}.ratio", v, "rolling-window MASE ratio, challenger / incumbent (robustness)", "ratio")
        sc = decision_sample(scored([e["model"], e["incumbent"]], "expanding", full))
        ps = {}
        for tgt in TARGETS:
            for g in GROUPS:
                p = compare(sc, e["model"], e["incumbent"], tgt, g)["p_value"]
                if not math.isnan(p):
                    rec(f"{tid}.test.{tgt}.{g}.p", p, "one-sided DM-HLN p-value", "probability")
                    ps[f"{tid}.test.{tgt}.{g}"] = p
        # registered family of twelve: a cell without a p-value (too few outcomes) is
        # recorded as missing and counted, so the adjustment is never weaker than registered
        rec(f"{tid}.test.family_missing", 12 - len(ps), "cells of the family of twelve with no p-value", "count", rtol=None)
        adj = holm12(ps, holm)
        nrej = 0
        for k in ps:
            rec(f"{k}.holm", adj[k], "Holm-adjusted within the registered family of twelve", "probability")
            nrej += adj[k] < alpha
        rec(f"{tid}.test.rejections", nrej, "Holm-adjusted p below alpha in the family", "count", rtol=None)
    # the incumbent at the end of the block against the start incumbent (all targets) and
    # against the univariate benchmark (price targets), decision origins, expanding window
    end = log[-1]["incumbent"] if not log[-1].get("accepted") else log[-1]["model"]
    sids = series_ids(accepted_until(log))
    rec(f"block{block}.end_is_start", int(end == START_INCUMBENT), "1 if no change was accepted up to this block", "flag", rtol=None)
    if end != START_INCUMBENT:
        sc = decision_sample(scored([end, START_INCUMBENT, "BENCH"], "expanding", full))
        for tgt in TARGETS:
            for g, steps in GROUPS.items():
                d = common(sc[(sc["target"] == tgt) & sc["step"].isin(steps)])
                mase = d.groupby("model")["loss"].mean()
                rec(f"block{block}.end.{tgt}.{g}.ratio_start", mase[end] / mase[START_INCUMBENT],
                    f"MASE of the block's final incumbent / MASE of {START_INCUMBENT}", "ratio")
                if "BENCH" in mase:
                    rec(f"block{block}.end.{tgt}.{g}.ratio_bench", mase[end] / mase["BENCH"],
                        "MASE of the block's final incumbent / MASE of the univariate benchmark", "ratio")
                    rec(f"block{block}.start.{tgt}.{g}.ratio_bench", mase[START_INCUMBENT] / mase["BENCH"],
                        f"MASE of {START_INCUMBENT} / MASE of the univariate benchmark", "ratio")
    return res


# ----------------------------------------------------------------------------- final checks
def final_spec(log: list[dict]) -> dict:
    """The start spec with every accepted change applied in test order."""
    spec = start_spec()
    for e in log:
        if e.get("accepted"):
            spec = apply_change(spec, next(t for t in block_tests(e["block"]) if t["id"] == e["id"]))
    return spec


def holdout_split(sc: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(holdout rows, decision rows) of a scored frame, by the registered origin ranges."""
    a, b = settings()["protocol"]["holdout_origins"]
    hold = sc[(sc["origin"] >= pd.Period(a, freq="Q")) & (sc["origin"] <= pd.Period(b, freq="Q"))]
    return hold, decision_sample(sc)


def final_checks(run: bool = False) -> dict:
    """settings_r4_b5.toml [final]: the four-lag check on the incumbent after block five, then
    the holdout score of the final model."""
    from forecasting.competition.data import full_data
    full = full_data()
    log = decide_block(5)
    inc_name = log[-1]["model"] if log[-1].get("accepted") else log[-1]["incumbent"]
    spec = final_spec(log)
    chal, chal_spec = "R4-L4", {**spec, "p": 4}
    if run:
        for w in ("expanding", "rolling"):
            f = OUT / f"{chal}_{w}.csv"
            if not f.exists() or not spec_matches(chal, w, chal_spec):
                backtest(chal, chal_spec, w)
    for w in ("expanding", "rolling"):
        if not spec_matches(chal, w, chal_spec):
            raise SystemExit(f"{chal}_{w}: made for another spec; rerun")
    sc = decision_sample(scored([chal, inc_name], "expanding", full))
    r = ratios(sc, chal, inc_name)
    ok, info = accept(r, "all")
    final = chal if ok else inc_name
    sc = scored([final, START_INCUMBENT, "B1", "BENCH"], "expanding", full)
    hold, dec = holdout_split(sc)
    out = {"accepted_tests": accepted_until(log), "incumbent_after_block5": inc_name, "vars": spec["vars"], "four_lags": {"ratios": r, "accepted": ok, **info},
           "final": final, "holdout": {}, "decision": {}}
    for name, d in (("holdout", hold), ("decision", dec)):
        for tgt in TARGETS:
            for g, steps in GROUPS.items():
                x = common(d[(d["target"] == tgt) & d["step"].isin(steps) & d["model"].isin([final, START_INCUMBENT])])
                x1 = common(d[(d["target"] == tgt) & d["step"].isin(steps) & d["model"].isin([final, "B1"])])
                xb = common(d[(d["target"] == tgt) & d["step"].isin(steps) & d["model"].isin([final, START_INCUMBENT, "BENCH"])])
                if x.empty:
                    continue
                mase = x.groupby("model")["loss"].mean()
                n = int(x[x["model"] == final]["origin"].nunique())
                out[name][(tgt, g)] = {"n_origins": n, "ratio_start": float(mase[final] / mase[START_INCUMBENT]),
                                       "ratio_b1": float((m1 := x1.groupby("model")["loss"].mean())[final] / m1["B1"]),
                                       **({"ratio_bench": float(mb[final] / mb["BENCH"]),
                                           "start_ratio_bench": float(mb[START_INCUMBENT] / mb["BENCH"])}
                                          if "BENCH" in (mb := xb.groupby("model")["loss"].mean()) else {})}
    return out


def report_final(produced_by: str) -> dict:
    from datalayer import record
    from forecasting.competition.evaluate import FIT_RTOL
    out = final_checks()
    sids = series_ids(out["accepted_tests"])
    res = {}
    a, b = settings()["protocol"]["holdout_origins"]
    c, d = settings()["protocol"]["decision_origins"]

    def rec(key, val, transform, units, per, rtol=FIT_RTOL):
        rid = f"comp.r4.final.{key}"
        record(rid, float(val), series_id=sids, units=units, transform=transform, period=per,
               produced_by=produced_by, kind="model", rtol=rtol)
        res[rid] = float(val)

    dp = f"decision origins {c}-{d}"
    for (tgt, g), v in out["four_lags"]["ratios"].items():
        rec(f"four_lags.{tgt}.{g}.ratio", v, "MASE of the final incumbent with 4 lags / with 2 lags", "ratio", dp)
    rec("four_lags.accepted", int(out["four_lags"]["accepted"]), "1 if 4 lags were kept", "flag", dp, rtol=None)
    rec("n_vars", len(out["vars"]), "variables in the final model", "count", dp, rtol=None)
    for name, per in (("holdout", f"holdout origins {a}-{b}"), ("decision", dp)):
        for (tgt, g), v in out[name].items():
            rec(f"{name}.{tgt}.{g}.n_origins", v["n_origins"], "origins with a published outcome in the group", "count", per, rtol=None)
            rec(f"{name}.{tgt}.{g}.ratio_start", v["ratio_start"], f"MASE of the final model / MASE of {START_INCUMBENT}", "ratio", per)
            rec(f"{name}.{tgt}.{g}.ratio_b1", v["ratio_b1"], "MASE of the final model / MASE of B1 (round one); descriptive, not in the registered [final] protocol", "ratio", per)
            if "ratio_bench" in v:
                rec(f"{name}.{tgt}.{g}.ratio_bench", v["ratio_bench"], "MASE of the final model / MASE of the univariate benchmark", "ratio", per)
                rec(f"{name}.{tgt}.{g}.start_ratio_bench", v["start_ratio_bench"], f"MASE of {START_INCUMBENT} / MASE of the benchmark", "ratio", per)
    return res
