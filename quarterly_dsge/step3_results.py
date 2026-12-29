"""Step 3 of 3: forecast and scenarios from the estimated DSGE.

    python step3_results.py             # options: --origin 2026Q4  --run <date>_<time>

Writes results/ in the run's folder: forecast.csv (median, 10th and 90th percentile, levels),
scenarios.csv (percent deviations from baseline, by quarter), and charts of both if
matplotlib is installed.
"""
from __future__ import annotations

import argparse
import sys

import common as C  # sets the numerical environment before numpy is imported

import numpy as np
import pandas as pd

from findsge import analysis as A
from findsge import estimate as E

TARGETS = {"x": ("export volume", 1.0, "EUR million, 2015 prices"), "m": ("import volume", 1.0, "EUR million, 2015 prices"),
           "px": ("export price", 100.0, "2015 = 100"), "pm": ("import price", 100.0, "2015 = 100"),
           "y": ("GDP", 1.0, "EUR million, 2015 prices")}
SCENARIOS = {"demand_minus1": "World demand 1% lower, lasting", "euro_minus10": "Euro 10% weaker, lasting",
             "ecb_plus100bp": "ECB rate 1 point higher, fading", "energy_plus20": "Energy prices 20% higher for a year",
             "export_share_minus5": "Export market share 5% lower, fading",
             "government_plus1gdp": "Government consumption up 1% of GDP, fading"}
SHOWN = {"y": "GDP", "x": "Export volume", "m": "Import volume", "px": "Export price", "pm": "Import price",
         "pc": "Consumer prices"}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--origin")
    ap.add_argument("--run")
    a = ap.parse_args()
    folder = C.pick_run(a.origin, a.run)
    if not (folder / "posterior" / "draws.npz").exists():
        sys.exit(f"{folder} is not estimated yet. Run step 2 first:  python step2_estimate.py")
    z = np.load(folder / "posterior" / "draws.npz")
    if str(z["fingerprint"]) != C.fingerprint(folder):
        sys.exit("The estimate was made with other data or model code. Run step 2 again.")
    ds = C.read_dataset(folder)
    post = E.Posterior(ds)
    draws = z["draws"].reshape(-1, z["draws"].shape[-1])
    n = min(C.SETTINGS["report"]["draws"], len(draws))
    systems = [post.ss(th) for th in draws[np.linspace(0, len(draws) - 1, n).round().astype(int)]]
    out = folder / "results"
    out.mkdir(exist_ok=True)

    fc = forecast(systems, post)
    fc.to_csv(out / "forecast.csv", index=False)
    print(f"DSGE, origin {ds.T}. Estimate: {z['method']}")
    for name, g in fc.groupby("variable", sort=False):
        print(f"\n{name} ({g['units'].iloc[0]})")
        print(g[["quarter", "median", "p10", "p90", "yoy_pct"]].to_string(index=False, float_format=lambda v: f"{v:,.1f}"))
    print("\nThe price bands are too narrow: in the backtest they held clearly fewer than 80% of outcomes.")

    slope = C.read_json(folder / "data" / "info.json")["euro_to_finland"]
    rows, paths = [], {}
    for name, f in A.scenarios(slope).items():
        S = np.array([100 * f(ss, ds.calib["shares"])[list(SHOWN)].to_numpy() for ss in systems])
        paths[name] = np.quantile(S, [0.1, 0.5, 0.9], axis=0)
        rows += [(name, v, h + 1, *paths[name][:, h, k]) for k, v in enumerate(SHOWN) for h in range(40)]
    sc = pd.DataFrame(rows, columns=["scenario", "variable", "quarter", "p10", "median", "p90"])
    sc.to_csv(out / "scenarios.csv", index=False)
    print("\nScenarios: percent from baseline in the fourth quarter (median)")
    t = sc[sc["quarter"] == 4].pivot(index="scenario", columns="variable", values="median").loc[list(SCENARIOS), list(SHOWN)]
    print(t.rename(index=SCENARIOS, columns=SHOWN).to_string(float_format=lambda v: f"{v:+.2f}"))
    print(f"\nwrote {out}")
    charts(out, ds, fc, paths)


def forecast(systems, post) -> pd.DataFrame:
    quarters = C.forecast_quarters(post.ds.T)
    f = A.forecast(systems, post, len(quarters), tuple(TARGETS))
    rows = []
    for v, (name, scale, units) in TARGETS.items():
        g = f[f["var"] == v]
        med = pd.Series(g["log_forecast"].to_numpy(), index=quarters)
        path = pd.concat([post.ds.levels[v], med])
        yoy = 100 * (np.exp(med.to_numpy() - path.reindex(quarters - 4).to_numpy()) - 1)
        for q, r, change in zip(quarters, g.itertuples(), yoy):
            rows.append({"variable": name, "quarter": str(q), "median": scale * np.exp(r.log_forecast),
                         "p10": scale * np.exp(r.q10), "p90": scale * np.exp(r.q90), "yoy_pct": change, "units": units})
    return pd.DataFrame(rows)


def charts(out, ds, fc: pd.DataFrame, paths: dict) -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("(no charts: `pip install matplotlib` to get them)")
        return
    fig, axes = plt.subplots(2, 3, figsize=(14, 7.5))
    for ax, (v, (name, scale, units)) in zip(axes.flat, TARGETS.items()):
        h, g = scale * np.exp(ds.levels[v].iloc[-40:]), fc[fc["variable"] == name]
        x = pd.PeriodIndex(g["quarter"], freq="Q").to_timestamp()
        ax.plot(h.index.to_timestamp(), h, color="#1f3a5f", lw=1.8, label="observed")
        ax.fill_between(x, g["p10"], g["p90"], color="#d9822b", alpha=0.25, lw=0, label="10th to 90th percentile")
        ax.plot(x, g["median"], color="#d9822b", lw=1.8, label="median forecast")
        ax.set_title(f"{name[0].upper() + name[1:]} ({units})", fontsize=10)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0, 0].legend(frameon=False, fontsize=8)
    axes.flat[-1].axis("off")
    fig.suptitle(f"DSGE forecast from {ds.T}")
    fig.tight_layout()
    fig.savefig(out / "forecast.png", dpi=150)
    plt.close(fig)
    fig, axes = plt.subplots(len(SCENARIOS), len(SHOWN), figsize=(16, 14), sharex=True)
    for r, (nm, title) in enumerate(SCENARIOS.items()):
        for k, (v, lab) in enumerate(SHOWN.items()):
            ax, q = axes[r, k], paths[nm][:, :40, k]
            ax.fill_between(range(1, 41), q[0], q[2], color="#2a6fbb", alpha=0.2, lw=0)
            ax.plot(range(1, 41), q[1], color="#2a6fbb", lw=1.8)
            ax.axhline(0, color="#666", lw=0.7)
            ax.spines[["top", "right"]].set_visible(False)
            if r == 0:
                ax.set_title(lab, fontsize=10)
        axes[r, 0].set_ylabel(title.replace(", ", ",\n").replace(" for a year", "\nfor a year"), fontsize=8)
    fig.suptitle("Percent from baseline, by quarter (median and 10th to 90th percentile)")
    fig.tight_layout()
    fig.savefig(out / "scenarios.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
