"""Run one registered head-to-head hypothesis of the competition from the committed
backtest (forecasts/competition/expanding.csv, written by forecasts/competition/r1_expanding.py).

The CSV is checked first against the integrity sums that r1_expanding.py recorded in
results/results.json (comp.r1.expanding.check.<model>.sum_log_forecast), so a test can
only use the backtest that the recompute check reproduces.
"""
from __future__ import annotations

import json
import re
import sys
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from datalayer import record  # noqa: E402
from forecasting.competition.backtest import settings  # noqa: E402
from forecasting.competition.data import full_data  # noqa: E402
from forecasting.competition.evaluate import FIT_RTOL, attach_outcomes, compare  # noqa: E402

CSV = ROOT / "forecasts" / "competition" / "expanding.csv"
FAMILY = {"h2-c3-vs-b2": ("C3", "B2"), "h2-c3-vs-b3": ("C3", "B3"), "h6-b3-vs-b2": ("B3", "B2")}


def hypothesis(hid: str) -> dict:
    (p,) = (ROOT / "hypotheses").glob(f"{hid}-*.md")
    txt = p.read_text().split("+++")[1]
    h = tomllib.loads(txt)
    m = re.search(r"\((FI_[A-Z_]+)\)", h["statement"])
    h["target"] = m.group(1)
    h["group"] = p.stem.rsplit("-", 1)[1]
    return h


def check_csv(bt: pd.DataFrame) -> None:
    """The CSV must be the one its backtest run wrote: check sums from expanding.meta.toml
    (written in the same run). Where results.json also holds them (recorded by
    r1_expanding.py), they must agree too; recompute re-derives those by rerunning."""
    meta = tomllib.loads(CSV.with_suffix(".meta.toml").read_text())["sum_log_forecast"]
    res = json.loads((ROOT / "results" / "results.json").read_text())["results"]
    for m in bt["model"].unique():
        got = float(bt[bt["model"] == m]["log_forecast"].sum())
        wants = [meta[m]]
        rid = f"comp.r1.expanding.check.{m}.sum_log_forecast"
        if rid in res:
            wants.append(res[rid]["value"])
        for want in wants:
            if not np.isclose(got, want, rtol=1e-10, atol=0):   # a 0.03 change in one row fails
                raise SystemExit(f"{CSV} does not match its check sum for {m}: {got} vs {want}; "
                                 "rerun r1_expanding.py")


def run(hid: str, produced_by: str) -> dict:
    h = hypothesis(hid)
    chal, inc = FAMILY[h["family"]]
    bt = pd.read_csv(CSV)
    check_csv(bt)
    sc = attach_outcomes(bt, full_data())
    last = pd.Period(settings()["backtest"]["last_origin"], freq="Q")
    sc = sc[sc["origin"] <= last]                 # the registered sample ends here
    r = compare(sc, chal, inc, h["target"], h["group"])
    if not np.isfinite(r["p_value"]):
        # a NaN p would sort arbitrarily in the Holm step-down: stop and report instead
        raise SystemExit(f"{hid}: degenerate DM test (n={r['n']}); report it, do not record a p-value")
    for k in ("p_value", "stat", "n", "mean_diff", "loss_challenger", "loss_incumbent"):
        record(f"{hid}.{k}", float(r[k]), series_id=h["series"], transform=f"one-sided DM-HLN, {chal} vs {inc}, {h['group']} steps",
               period=f"origins {r['first']}-{r['last']} (complete {h['group']} outcomes)", produced_by=produced_by, kind="model", rtol=FIT_RTOL,
               units={"p_value": "p-value", "n": "count", "stat": "dimensionless"}.get(k, "scaled loss"))
    return r
