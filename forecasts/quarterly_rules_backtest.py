#!/usr/bin/env python3
"""Backtest of the operational BVAR (quarterly/) against the competition's data rules.

    python forecasts/quarterly_rules_backtest.py      (a few minutes on four cores)

The operational scripts differ from the competition model B1-CPB-L2 in two rules: each
indicator has a fixed publication delay (the competition inferred it from the vintage date),
and quarters not yet published are drawn in the simulation instead of kept at their AR(1)
extension. Both versions forecast from every origin 2013Q1-2026Q2 with the code in
quarterly/ and today's pinned vintages. Errors are scaled by the mean absolute one-quarter
change up to the origin, as in the competition. Records results quarterly.* (kind model).
"""
from __future__ import annotations

import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "quarterly")]

import common as C  # noqa: E402  (sets the numerical environment before numpy)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import download as DL  # noqa: E402
import step1_data as S1  # noqa: E402
import step2_bvar as S2  # noqa: E402
from datalayer import record  # noqa: E402
from datalayer.load import raw_path  # noqa: E402
from datalayer.registry import get  # noqa: E402
from forecasting.competition.data import full_data  # noqa: E402
from forecasting.models import mase_scale  # noqa: E402

SPAN, STEPS = "2013Q1-2026Q2", 13
GROUPS = {"nowcast": range(1, 3), "short": range(3, 6), "medium": range(6, 14)}
NAMES = {"x_vol": "x", "m_vol": "m", "x_p": "px", "m_p": "pm"}


def pinned() -> dict:
    """The pinned vintages, read with the operational scripts' own parsers."""
    import hashlib
    import json
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        manifest = {}
        for sid in S1.SOURCES:
            s, src = get(sid), raw_path(get(sid))
            content = src.read_bytes()
            if hashlib.sha256(content).hexdigest() != s.sha256:
                raise SystemExit(f"{sid}: not the pinned file")
            (Path(d) / f"{sid}{src.suffix}").write_bytes(content)
            manifest[sid] = {"file": f"{sid}{src.suffix}", "vintage": s.vintage, "sha256": s.sha256}
        (Path(d) / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        return DL.read_downloads(S1.SOURCES, Path(d))[0]


def start() -> None:
    """Read the data once in each worker."""
    global RAW, Q, M, DELAYS, WEIGHTS, SHARES
    RAW = pinned()
    Q, M = S1.national_accounts(RAW), S1.monthly_indicators(RAW)
    fixed = S1.publication_delays(M)
    lags = full_data().lags
    inferred = {k: lags.get(k, lags["world_trade"]) for k in fixed}      # regions: same file as world trade
    DELAYS = {"operational": fixed, "competition": inferred}
    WEIGHTS = S1.cpb_region_weights(RAW["BIS_EER_WEIGHTS_BROAD"])
    SHARES = S1.input_output_import_shares(RAW)


def score(x: np.ndarray, y: pd.Series, T: pd.Period) -> list:
    """(step, scaled error of the median, inside the 80 percent band) for each published
    outcome. x: simulated logs (draws x steps); y: the series in logs."""
    scale, out = mase_scale(np.exp(y.loc[:T])), []
    for i, p in enumerate(C.forecast_quarters(T)[:STEPS]):
        if not np.isnan(y.get(p, np.nan)):
            lo, mid, hi = np.quantile(x[:, i], [0.1, 0.5, 0.9])
            out.append((i + 1, abs(np.exp(y[p]) - np.exp(mid)) / scale, bool(lo <= y[p] <= hi)))
    return out


def one(origin: str) -> list:
    T, rows = C.quarter(origin), []
    for version, delays in DELAYS.items():
        data, notes = S1.bvar_inputs(Q, M, delays, WEIGHTS, SHARES, T)
        unpublished = notes["edge_filled_quarters"] if version == "operational" else {}
        paths = S2.simulate_paths(data, S2.fit_hyperparameters(data), unpublished)
        for tgt, v in NAMES.items():
            x = paths[:, :, list(data.columns).index(tgt)]
            rows += [(version, v, origin, *r) for r in score(x, Q[tgt], T)]
    return rows


def main() -> None:
    origins = [str(p) for p in pd.period_range(*SPAN.split("-"), freq="Q")]
    with ProcessPoolExecutor(4, initializer=start) as ex:
        rows = [r for rs in ex.map(one, origins) for r in rs]
    d = pd.DataFrame(rows, columns=["version", "var", "origin", "step", "loss", "inside"])
    d["group"] = d["step"].map({s: g for g, steps in GROUPS.items() for s in steps})
    t = d.groupby(["var", "group", "version"]).agg(loss=("loss", "mean"), cover=("inside", "mean")).unstack()
    ratio = t["loss"]["operational"] / t["loss"]["competition"]
    sids = sorted(sid for sid in S1.SOURCES if sid not in S1.FACTOR_MODEL_ONLY)

    def rec(rid, value, transform, units):
        record(f"quarterly.{rid}", float(value), series_id=sids, transform=transform, period=SPAN,
               produced_by="forecasts/quarterly_rules_backtest.py", units=units, kind="model", rtol=1e-3)
    for (v, g), r in ratio.items():
        rec(f"{v}.{g}.ratio", r, "error of the operational BVAR relative to the competition's data rules", "ratio")
        rec(f"{v}.{g}.cover", 100 * t["cover"]["operational"][v, g], "share of outcomes inside the operational BVAR's 80 percent band", "percent")
    rec("mean_ratio", np.exp(np.log(ratio).mean()), "geometric mean over variables and horizons of the error ratio", "ratio")
    for k, vs in (("volumes", ("x", "m")), ("prices", ("px", "pm"))):
        c = 100 * t["cover"]["operational"].loc[list(vs)]     # all horizons of the two variables
        rec(f"cover_{k}.min", c.min(), f"lowest coverage of the 80 percent band over horizons, {k}", "percent")
        rec(f"cover_{k}.max", c.max(), f"highest coverage of the 80 percent band over horizons, {k}", "percent")
    print(ratio.round(3).unstack(), "\n", (100 * t["cover"]).round(1), "\nmean ratio", round(np.exp(np.log(ratio).mean()), 4))


if __name__ == "__main__":
    main()
