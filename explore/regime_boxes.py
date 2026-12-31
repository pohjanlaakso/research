#!/usr/bin/env python3
"""Sort the stored backtest errors into four growth/inflation boxes (regime_boxes.toml).

    python explore/regime_boxes.py

Offline; runs no model. Reads the committed backtest CSVs and pinned series only. Writes
explore/regime_boxes_quarters.csv, explore/regime_boxes_scores.csv and results regime.*.
"""
from __future__ import annotations

import sys
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from forecasting.competition.evaluate import GROUPS  # noqa: E402

CFG = tomllib.loads((ROOT / "explore" / "regime_boxes.toml").read_text(encoding="utf-8"))
PRODUCED_BY = "explore/regime_boxes.py"
COMP = ROOT / "forecasts" / "competition"
BOXES = ["goldilocks", "overheating", "stagflation", "low_low"]
AXIS_SERIES = ["EA_EUROSTAT_GDP_YOY_Q", "EA_EUROSTAT_HICP_YOY_M", "EA_ECB_SPF_GDP_Q", "EA_ECB_SPF_HICP_M"]
IMPLIED = {"FI_EXP_PRICE_SA": ("FI_EXP_VAL_SA", "FI_EXP_VOL_SA"),
           "FI_IMP_PRICE_SA": ("FI_IMP_VAL_SA", "FI_IMP_VOL_SA")}
KEYS = ["origin", "target", "model", "step", "period"]


# ------------------------------------------------------------------------------ boxes
def box(growth_gap: pd.Series, inflation_gap: pd.Series) -> pd.Series:
    """Box per quarter from the two distances to the lines; a missing distance is an error."""
    d = pd.DataFrame({"g": growth_gap, "p": inflation_gap})
    if d.isna().any().any():
        raise ValueError(f"missing axis values: {list(d.index[d.isna().any(axis=1)])}")
    d = d.round(9)      # a quarterly mean of exactly the line must not fall below it by float noise
    g, p = d["g"] >= 0, d["p"] >= 0
    return pd.Series(np.select([g & ~p, g & p, ~g & p], BOXES[:3], BOXES[3]), index=d.index)


def _series(d: pd.DataFrame, freq: str) -> pd.Series:
    s = pd.Series(d["value"].to_numpy(float),
                  index=pd.PeriodIndex(d["period"].str.replace("-Q", "Q"), freq=freq)).sort_index()
    if s.index.has_duplicates:
        raise ValueError("duplicate periods")
    return s


def classify(gdp: pd.DataFrame, hicp: pd.DataFrame, spf_gdp: pd.DataFrame, spf_hicp: pd.DataFrame) -> pd.DataFrame:
    """Axis values and both versions' box for every target quarter."""
    q = pd.period_range(*CFG["boxes"]["quarters"], freq="Q")
    g, h = _series(gdp, "Q").reindex(q), _series(hicp, "M")
    months = h.groupby(h.index.asfreq("Q")).agg(["mean", "size"])
    hq = months["mean"].where(months["size"] == 3).reindex(q)
    lt = _series(spf_gdp[spf_gdp["FCT_HORIZON"] == "LT"], "Q").reindex(q)
    g1 = _series(spf_gdp[spf_gdp["FCT_HORIZON"] == "P9M"], "Q").reindex(q)
    last = q.asfreq("M", how="end")
    h_last, h1 = (pd.Series(s.reindex(last).to_numpy(), index=q) for s in (h, _series(spf_hicp, "M")))
    out = pd.DataFrame({"gdp_yoy": g, "hicp_yoy": hq, "hicp_yoy_last_month": h_last,
                        "spf_growth_longer_term": lt, "spf_growth_1y": g1, "spf_hicp_1y": h1})
    out["level"] = box(g - lt, hq - CFG["boxes"]["level"]["inflation_line"])
    out["surprise"] = box(g - g1, h_last - h1)
    return out


# -------------------------------------------------------------------------- forecasts
def implied_prices(bt: pd.DataFrame) -> pd.DataFrame:
    """Price forecasts implied by a model's value and volume forecasts (logs)."""
    out = []
    for tgt, (val, vol) in IMPLIED.items():
        on = ["origin", "model", "step", "period"]
        a, b = (bt[bt["target"] == t].set_index(on)["log_forecast"] for t in (val, vol))
        if not a.index.sort_values().equals(b.index.sort_values()):
            raise ValueError(f"{tgt}: value and volume forecasts do not match")
        out.append((a - b).reset_index().assign(target=tgt))
    return pd.concat(out, ignore_index=True)


def forecasts() -> pd.DataFrame:
    from forecasting.competition.round3 import TARGETS
    m = CFG["models"]

    def read(path, models):
        d = pd.read_csv(path)
        d = d[d["model"].isin(models)]
        missing = set(models) - set(d["model"])
        if missing:
            raise ValueError(f"{path.name}: no forecasts of {sorted(missing)}")
        return d

    vol_bench = read(COMP / "expanding.csv", [m["benchmark"]])
    vol_bench = vol_bench[vol_bench["target"].isin(["FI_EXP_VOL_SA", "FI_IMP_VOL_SA"])]
    own = pd.concat([read(COMP / "r3b_expanding.csv", [m["baseline"]]),
                     read(COMP / "r3_expanding.csv", [m["benchmark"]]),      # prices
                     vol_bench,
                     read(ROOT / "forecasts" / "price" / "p1_expanding.csv", m["price_rivals"])])
    riv = pd.concat([read(COMP / "r2_expanding.csv", ["A2", "A3"]), read(COMP / "c1" / "C1_expanding.csv", ["C1"]),
                     read(COMP / "expanding.csv", ["E1"]), read(COMP / "r2_expanding_final.csv", ["R2FINAL"])])
    if set(riv["model"]) != set(m["rivals"]):
        raise ValueError("rivals differ from regime_boxes.toml")
    riv = pd.concat([riv, implied_prices(riv)])
    bt = pd.concat([own, riv], ignore_index=True)
    bt = bt[bt["target"].isin(TARGETS)][[*KEYS, "log_forecast", "q10", "q90"]]
    if bt.duplicated(KEYS).any():
        raise ValueError("duplicate forecasts")
    for c in ("origin", "period"):
        bt[c] = pd.PeriodIndex(bt[c], freq="Q")
    return bt


# ---------------------------------------------------------------------------- scoring
def by_box(sc: pd.DataFrame, boxes: pd.Series, drop=()) -> pd.DataFrame:
    """Mean loss per target, horizon group, box and model, the ratio to the baseline's, the
    baseline's interval coverage, and how many target quarters stand behind it. Models are
    compared on the same forecasts: a (origin, step) missing for one model is an error."""
    base = CFG["models"]["baseline"]
    d = sc.dropna(subset=["outcome"]).copy()
    models = d.groupby("target")["model"].unique()
    d["box"] = d["period"].map(boxes)
    if d["box"].isna().any():
        raise ValueError(f"no box for {sorted(set(d['period'][d['box'].isna()]))}")
    d = d[~d["period"].isin(list(drop))]
    rows = []
    for g, steps in GROUPS.items():
        for (tgt, b), x in d[d["step"].isin(steps)].groupby(["target", "box"]):
            loss = x.pivot(index=["origin", "step"], columns="model", values="loss").reindex(columns=models[tgt])
            if loss.isna().any().any():
                raise ValueError(f"{tgt} {g} {b}: models are scored on different forecasts")
            mean, own = loss.mean(), x[x["model"] == base]
            for mod in mean.index:
                rows.append({"target": tgt, "group": g, "box": b, "model": mod, "loss": mean[mod],
                             "ratio_to_baseline": mean[mod] / mean[base],
                             "coverage80": own["inside"].mean() if mod == base else np.nan,
                             "forecasts": len(loss), "quarters": x["period"].nunique(),
                             "first_quarter": str(x["period"].min()), "last_quarter": str(x["period"].max()),
                             "thin": x["period"].nunique() < CFG["report"]["min_quarters"]})
    return pd.DataFrame(rows)


def compare(x: pd.DataFrame) -> dict:
    """The baseline against the benchmark and its best rival in one box (rows of by_box)."""
    base, bench = CFG["models"]["baseline"], CFG["models"]["benchmark"]
    x = x.set_index("model")
    loss = x["loss"]
    return {"mase": loss[base], "coverage80": x.loc[base, "coverage80"], "vs_bench": loss[base] / loss[bench],
            "vs_best_rival": loss[base] / loss.drop([base, bench]).min()}


def main() -> None:
    from datalayer import load, record
    from forecasting.competition.data import full_data
    from forecasting.competition.evaluate import FIT_RTOL
    from forecasting.competition.report import INPUTS
    from forecasting.competition.round3 import TARGETS
    from forecasting.price.score_p1 import SERIES, score_frame

    q = classify(*(load(s) for s in AXIS_SERIES))
    full = full_data()
    levels = {t: np.exp(full.q[c].dropna()) for t, c in TARGETS.items()}
    sc = score_frame(forecasts(), levels, "expanding", 0)
    pandemic = pd.period_range(*CFG["pandemic"]["quarters"], freq="Q")
    scores = pd.concat([by_box(sc, q[v], drop).assign(version=v, sample=s)
                        for v in ("level", "surprise")
                        for s, drop in (("all", ()), ("ex_pandemic", pandemic))], ignore_index=True)
    out = ROOT / "explore"
    q.rename_axis("quarter").to_csv(out / "regime_boxes_quarters.csv")
    scores.to_csv(out / "regime_boxes_scores.csv", index=False)

    per = "-".join(CFG["boxes"]["quarters"])
    for v in ("level", "surprise"):
        for s, x in (("all", q[v]), ("ex_pandemic", q[v].drop(pandemic))):
            for b in BOXES:
                record(f"regime.{v}.{s}.{b}.quarters", int((x == b).sum()), series_id=AXIS_SERIES, units="count",
                       transform="target quarters in the box (explore/regime_boxes.toml)", period=per,
                       produced_by=PRODUCED_BY, kind="model")
    sids = list(dict.fromkeys([*INPUTS, *SERIES, *AXIS_SERIES]))
    base, bench = CFG["models"]["baseline"], CFG["models"]["benchmark"]

    def rec(key, val, transform, period, units="ratio", rtol=FIT_RTOL):
        record(key, float(val), series_id=sids, units=units, transform=transform, period=period,
               produced_by=PRODUCED_BY, kind="model", rtol=rtol)

    for (v, s, t, g, b), x in scores.groupby(["version", "sample", "target", "group", "box"]):
        rid = f"regime.{v}.{s}.{t}.{g}.{b}"
        c = compare(x)
        first = x.iloc[0]
        p = f"{first['first_quarter']}-{first['last_quarter']}" + (" without " + "-".join(CFG["pandemic"]["quarters"])
                                                                   if s == "ex_pandemic" else "")
        thin = f"; fewer than {CFG['report']['min_quarters']} target quarters, no conclusion" if first["thin"] else ""
        rec(f"{rid}.mase", c["mase"], f"mean scaled absolute error of {base} in the box{thin}", p)
        rec(f"{rid}.coverage80", c["coverage80"], f"share of outcomes inside {base}'s 80% interval{thin}", p)
        rec(f"{rid}.vs_bench", c["vs_bench"], f"MASE of {base} relative to {bench}{thin}", p)
        rec(f"{rid}.vs_best_rival", c["vs_best_rival"],
            f"MASE of {base} relative to the rival with the lowest MASE in the box (chosen after the fact){thin}", p)
        rec(f"{rid}.quarters", first["quarters"], "distinct target quarters behind the box's mean errors", p, "count", None)


if __name__ == "__main__":
    main()
