"""Run the B1-CPB Bayesian VAR on your own computer and print and plot its export and
import volume forecasts. How-to: docs/run-bvar-locally.md.

This reuses the repository's own code and pinned data (no reimplementation): data from
data/raw/ through `forecasting.competition.data.full_data()`, the model from
`forecasting.competition.round3.origin_r3(..., model="B1-CPB")`, exactly as in the
round-three backtest. Nothing is written to results/ or forecasts/; it only prints, and
saves a CSV and a PNG to the output folder you choose.

    python scripts/run_bvar_local.py                     # latest quarter, expanding window
    python scripts/run_bvar_local.py --window rolling    # the 40-quarter rolling window
    python scripts/run_bvar_local.py --origin 2025Q4     # forecast as if made at 2025Q4
"""
from __future__ import annotations

import os

# Same numerical settings as the recorded results (results differ slightly across CPU
# kernels otherwise). Must be set before numpy is imported.
os.environ["OPENBLAS_CORETYPE"] = "Haswell"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd

from forecasting.competition import round3 as R3
from forecasting.competition.data import full_data

TARGETS = {"FI_EXP_VOL_SA": ("x_vol", "Exports of goods and services, volume"),
           "FI_IMP_VOL_SA": ("m_vol", "Imports of goods and services, volume")}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--origin", help="last quarter of data to use, e.g. 2026Q3 (default: latest)")
    ap.add_argument("--window", choices=["expanding", "rolling"], default="expanding")
    ap.add_argument("--out", default="bvar_output", help="folder for the CSV and PNG (git-ignored; not recorded results)")
    ap.add_argument("--no-plot", action="store_true")
    a = ap.parse_args()

    full = full_data()                                       # pinned vintages in data/raw/
    q = full.q
    last = q[["x_vol", "m_vol"]].dropna().index.max()
    T = pd.Period(a.origin, freq="Q") if a.origin else last
    if T > last:
        sys.exit(f"--origin {T} is after the last quarter with national accounts data ({last})")
    print(f"B1-CPB, origin {T} (data published by end of {R3.cutoff(T)}), {a.window} window")
    t0 = time.time()
    rows, info = R3.origin_r3(full, T, a.window, "B1-CPB")
    print(f"estimated in {time.time() - t0:.0f} s; lambda (overall prior tightness) = "
          f"{info['lambda']:.3f}, mu = {info['mu']:.3f}, delta = {info['delta']:.3f}, "
          f"optimiser converged: {info['opt_success']}")

    f = pd.DataFrame(rows, columns=R3.COLS)
    f = f[f["target"].isin(TARGETS)].copy()
    hist = {t: np.exp(q[c].loc[:T].dropna()) for t, (c, _) in TARGETS.items()}
    for col in ("log_forecast", "q10", "q90"):
        f[col.replace("log_forecast", "median")] = np.exp(f[col])
    # growth OF THE MEDIAN PATH against the same quarter a year earlier (history where needed);
    # a ratio of medians, not the posterior median of growth (they differ from step 5 on)
    out = []
    for t, g in f.groupby("target", sort=False):
        lvl = pd.concat([hist[t], pd.Series(g["median"].to_numpy(), index=pd.PeriodIndex(g["period"], freq="Q"))])
        per = pd.PeriodIndex(g["period"], freq="Q")
        prev = lvl.reindex(per - 4).to_numpy()        # same quarter a year earlier, by period
        g = g.assign(yoy_pct=(g["median"].to_numpy() / prev - 1) * 100)
        out.append(g)
    f = pd.concat(out)

    for t, (c, label) in TARGETS.items():
        g = f[f["target"] == t]
        print(f"\n{label} ({t}), EUR million at reference-year 2015 prices, seasonally adjusted")
        print(g[["period", "median", "q10", "q90", "yoy_pct"]]
              .rename(columns={"median": "median", "q10": "10th pct", "q90": "90th pct",
                               "yoy_pct": "y/y % of median path"})
              .to_string(index=False, float_format=lambda v: f"{v:,.1f}"))
        lvl = pd.concat([hist[t], pd.Series(g["median"].to_numpy(), index=pd.PeriodIndex(g["period"], freq="Q"))])
        yr = lvl.groupby(lvl.index.year).agg(["sum", "count"])
        yr = yr[yr["count"] == 4]["sum"]
        ann = (yr / yr.shift(1) - 1).dropna() * 100
        ann = ann[ann.index >= T.year]
        print("annual growth of the median path (sum of quarters; observed where available), %: "
              + ", ".join(f"{y}: {v:+.1f}" for y, v in ann.items()))

    od = Path(a.out)
    od.mkdir(parents=True, exist_ok=True)
    csv = od / f"b1cpb_{T}_{a.window}.csv"
    f.drop(columns=["log_forecast"]).to_csv(csv, index=False)
    print(f"\nsaved {csv}")
    if a.no_plot:
        return
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib is not installed: `pip install matplotlib` for the chart (or use --no-plot)")
        return
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    for ax, (t, (c, label)) in zip(axes, TARGETS.items()):
        h = hist[t].loc[T - 39:]
        g = f[f["target"] == t]
        x = pd.PeriodIndex(g["period"], freq="Q").to_timestamp()
        x0, y0 = h.index[-1:].to_timestamp(), h.to_numpy()[-1:]      # join the line to the last observation
        ax.plot(h.index.to_timestamp(), h.to_numpy(), color="#1f3a5f", lw=1.8, label="observed")
        ax.fill_between(x, g["q10"], g["q90"], color="#d9822b", alpha=0.25, lw=0, label="10th to 90th percentile")
        ax.plot(x0.append(x), np.r_[y0, g["median"]], color="#d9822b", lw=1.8, label="median forecast")
        ax.set_title(label, fontsize=11)
        ax.grid(alpha=0.3)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("EUR million, 2015 prices, SA")
    axes[0].legend(frameon=False, fontsize=9, loc="upper left")
    fig.suptitle(f"B1-CPB forecast from {T} ({a.window} window)", fontsize=12)
    fig.tight_layout()
    png = od / f"b1cpb_{T}_{a.window}.png"
    fig.savefig(png, dpi=150)
    print(f"saved {png}")


if __name__ == "__main__":
    main()
