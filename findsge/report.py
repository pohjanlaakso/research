#!/usr/bin/env python3
"""Results of the Finland DSGE at the recorded origin (meta.ORIGIN), from the saved posterior,
backtest and sensitivity runs. For a new quarter use the folder quarterly_dsge/.

    python findsge/report.py        (about three minutes)

Refuses saved draws or backtests made with other code or data. Records every figure the
note quotes as results findsge.* (kind model) and writes the tables and figures in
findsge/output/. Offline and deterministic given the saved files.
"""
import os
import sys
from pathlib import Path

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ[_k] = _v

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import datalayer  # noqa: E402
from findsge import analysis as A  # noqa: E402
from findsge import estimate as E  # noqa: E402
from findsge import model as Mo  # noqa: E402
from findsge.data import dataset, euro_to_finland  # noqa: E402
from findsge.meta import ORIGIN, SERIES, check  # noqa: E402
from forecasting.competition import data as CD  # noqa: E402
from forecasting.competition import round3 as R3  # noqa: E402
from forecasting.competition.evaluate import GROUPS  # noqa: E402
from forecasting.competition.report import INPUTS  # noqa: E402

SPAN = "2013Q1-2026Q2"         # origins of the backtest
H = A.SCENARIO_LENGTH
HF = 13                        # forecast horizon, quarters (2026Q4-2029Q4, as the BVAR)
NDRAW = 200                    # posterior draws behind the bands (evenly spaced over the chains)
OUT = ROOT / "findsge" / "output"
PRODUCED_BY = "findsge/report.py"
BVAR = "B1-CPB-L2"
BOTH = sorted({*SERIES, *INPUTS})      # behind figures that use the BVAR (as comp.r3b.* lists them)
VARS = ["y", "x", "m", "px", "pm", "pc", "ph", "w", "c", "inv", "n"]
RECORDED = ("y", "x", "m", "px", "pm", "pc")      # the other variables are only in scenarios.csv
HORIZONS = {"first_quarter": slice(0, 1), "first_year": slice(0, 4), "third_year": slice(8, 12),
            "tenth_year": slice(36, 40)}


def rec(rid, value, transform, units, period=ORIGIN, series=SERIES):
    datalayer.record(f"findsge.{rid}", float(value), series_id=series, transform=transform, period=period,
                     produced_by=PRODUCED_BY, units=units, kind="model", rtol=1e-6)


def main() -> None:
    meta = check(OUT / f"posterior_{ORIGIN}.meta.toml", ORIGIN)
    check(OUT / "backtest.meta.toml", "backtest")
    check(OUT / "sensitivity.meta.toml", "sensitivity")
    z = np.load(OUT / f"posterior_{ORIGIN}.npz")
    mode, chains = z["mode"], z["draws"]
    draws = chains.reshape(-1, chains.shape[-1])
    ds = dataset(ORIGIN)
    post = E.Posterior(ds)

    # ------------------------------------------------ settings, calibration, estimates
    for k, v in {"n_obs": len(post.obs_names), "n_estimated": len(Mo.NAMES), "n_chains": len(chains),
                 "n_shocks": len(Mo.FOREIGN_SHOCKS) + len(Mo.DOM_SHOCKS), "n_noise": len(Mo.NOISE),
                 "draws_kept": len(draws), "draws_used": NDRAW, "min_ess": round(float(z["ess"].min()))}.items():
        rec(f"settings.{k}", v, "count", "count")
    rec("settings.max_rhat", meta["max_rhat"], "largest split R-hat over the parameters", "ratio")
    for k, v in ds.calib["mu"].items():
        rec(f"calib.import_content_{k}", 100 * v, f"total import content of {k}, input-output tables, scaled to the import share of GDP", "percent")
    rec("calib.fuel_share", 100 * ds.calib["w_e"], "refined fuels as a share of household consumption at basic prices, input-output table", "percent",
        series="FI_NAIO_USE_BP_TOTAL_A")
    rec("calib.alpha", ds.calib["alpha"], "capital share, one minus the in-window mean labour share", "share")
    rec("calib.ecb_rate_ar1", post.fv.A[-1, -1], "autoregressive coefficient of the ECB rate in the foreign block", "parameter")
    rec("calib.io_year", ds.calib["io_year"], "year of the input-output table used", "year")
    rows = []
    for j, P in enumerate(Mo.PARAMS):
        q10, q50, q90 = np.quantile(draws[:, j], [0.1, 0.5, 0.9])
        rows.append({"parameter": P[0], "meaning": P[6], "prior": P[1], "prior_mean": P[2], "prior_sd": P[3],
                     "mode": mode[j], "median": q50, "q10": q10, "q90": q90, "rhat": z["rhat"][j], "ess": z["ess"][j]})
        for lab, val in (("median", q50), ("q10", q10), ("q90", q90), ("prior_mean", P[2])):
            rec(f"param.{P[0]}.{lab}", val, f"{lab} of {P[0]} ({P[6]})", "parameter")
    pd.DataFrame(rows).to_csv(OUT / "parameters.csv", index=False)

    # ------------------------------------------------ scenarios and variance shares
    slope = euro_to_finland(ds.T)
    rec("calib.euro_to_finland", slope, "OLS slope of Finland's on the euro's nominal effective rate, quarterly log changes", "ratio",
        series=["FI_BIS_EER_M", "PARTNERS_BIS_EER_M"])
    pick = draws[np.linspace(0, len(draws) - 1, NDRAW).round().astype(int)]
    sims, shares = {}, []
    for th in pick:
        ss = post.ss(th)
        for nm, f in A.scenarios(slope).items():
            sims.setdefault(nm, []).append(100 * f(ss, ds.calib["shares"])[VARS].to_numpy())
        shares.append({v: A.variance_shares(ss, v, HF) for v in ("x", "m", "px", "pm", "y", "pc")})
    table, paths = [], {}
    for nm, S in sims.items():
        S = np.array(S)                                   # draws x quarters x variables
        paths[nm] = np.quantile(S, [0.1, 0.5, 0.9], axis=0)
        src = [*SERIES, "PARTNERS_BIS_EER_M"] if nm == "euro_minus10" else SERIES      # its size uses the slope
        for hz, sl in HORIZONS.items():
            avg = np.quantile(S[:, sl].mean(axis=1), [0.1, 0.5, 0.9], axis=0)
            for k, v in enumerate(VARS):
                table.append((nm, v, hz, *avg[:, k]))
                for lab, x in zip(("q10", "median", "q90"), avg[:, k] if v in RECORDED else ()):
                    rec(f"scen.{nm}.{v}.{hz}.{lab}", x, f"deviation from baseline, {hz.replace('_', ' ')} average, {lab}", A.LOG_PERCENT, series=src)
        k = VARS.index("pc")
        for lab, x in zip(("q10", "median", "q90"), np.quantile(S[:, 3, k], [0.1, 0.5, 0.9])):
            rec(f"scen.{nm}.pc.after_four_quarters.{lab}", x, f"consumer price level in the fourth quarter, deviation from baseline, {lab}", A.LOG_PERCENT, series=src)
    pd.DataFrame(table, columns=["scenario", "variable", "horizon", "q10", "median", "q90"]).to_csv(
        OUT / "scenarios.csv", index=False)
    for v in shares[0]:
        g = pd.DataFrame([s[v] for s in shares])
        for c in g:
            rec(f"fevd.{v}.{c}", 100 * g[c].median(), f"share of the {HF}-quarter forecast-error variance of {v}, posterior median", "percent")

    # ------------------------------------------------ backtest against the BVAR
    full = CD.full_data()
    bv = R3.scored("expanding", full, "r3b")
    bv = bv[bv["model"] == BVAR]
    key = ["target", "origin", "step"]
    bt = pd.read_csv(OUT / "backtest.csv")
    if bt["origin"].nunique() != len(pd.period_range(*SPAN.split("-"), freq="Q")):
        raise SystemExit("backtest.csv does not hold all origins: run findsge/backtest.py")
    bt["origin"] = pd.PeriodIndex(bt["origin"], freq="Q")
    d = bt[key + ["log_forecast", "q10", "q90"]].merge(bv[key + ["outcome", "scale", "loss", "q10", "q90"]],
                                                       on=key, suffixes=("", "_bvar"), validate="one_to_one")
    if len(d) != len(bt):
        raise SystemExit("some DSGE forecasts have no BVAR forecast to compare with")
    d = d.dropna(subset=["outcome"])
    d = d.rename(columns={"loss": "loss_bvar"})
    d["loss"] = (d["outcome"] - np.exp(d["log_forecast"])).abs() / d["scale"]
    out = []
    for tgt, v in A.TARGETS.items():
        for g, steps in GROUPS.items():
            s = d[(d["target"] == tgt) & d["step"].isin(steps)]
            ly = np.log(s["outcome"])
            r = {"variable": v, "horizon": g, "dsge": s["loss"].mean(), "bvar": s["loss_bvar"].mean(), "n": len(s),
                 "cover_dsge": 100 * ((ly >= s["q10"]) & (ly <= s["q90"])).mean(),
                 "cover_bvar": 100 * ((ly >= s["q10_bvar"]) & (ly <= s["q90_bvar"])).mean()}
            r["ratio"] = r["dsge"] / r["bvar"]
            out.append(r)
            for k, u in (("dsge", "ratio"), ("bvar", "ratio"), ("ratio", "ratio"), ("cover_dsge", "percent"), ("cover_bvar", "percent"), ("n", "count")):
                rec(f"backtest.{v}.{g}.{k}", r[k], {"dsge": "DSGE mean absolute scaled error, median over parameter draws at each origin", "bvar": f"{BVAR} mean absolute scaled error on the same forecasts",
                    "ratio": f"DSGE error relative to {BVAR} (below one: DSGE better)", "cover_dsge": "share of outcomes inside the DSGE 80 percent band (with uncertainty about the parameters in findsge/model.py)",
                    "cover_bvar": f"share of outcomes inside the {BVAR} 80 percent band", "n": "forecasts scored"}[k], u, SPAN, BOTH)
    res = pd.DataFrame(out)
    res.to_csv(OUT / "backtest_summary.csv", index=False)
    rec("backtest.n_better", int((res["ratio"] < 1).sum()), f"variable-horizon groups where the DSGE beats {BVAR}", "count", SPAN, BOTH)
    rec("backtest.n_groups", len(res), "variable-horizon groups compared", "count", SPAN)
    rec("backtest.n_origins", d["origin"].nunique(), "forecast origins scored", "count", SPAN)
    rec("backtest.mean_ratio", np.exp(np.log(res["ratio"]).mean()), f"geometric mean over groups of DSGE error relative to {BVAR}", "ratio", SPAN, BOTH)

    # ------------------------------------------------ forecast from 2026Q3
    f = A.forecast([post.ss(th) for th in pick], post, HF)
    last = ds.levels.iloc[-1]
    now = R3._checked(ROOT / "forecasts" / "competition" / "r3b_expanding.csv")
    now = now[(now["model"] == BVAR) & (now["origin"].astype(str) == ORIGIN)]
    for tgt, v in A.TARGETS.items():
        a = f[f["var"] == v].set_index("step")["log_forecast"]
        b = now[now["target"] == tgt].set_index("step")["log_forecast"]
        for m, s in (("dsge", a), ("bvar", b)):
            rec(f"forecast.{v}.{m}", 100 * (np.exp(s[HF] - last[v]) - 1), f"{m} forecast change {ds.T} to {ds.T + HF}", "percent", f"{ds.T}-{ds.T + HF}", SERIES if m == "dsge" else BOTH)
    y = f[f["var"] == "y"].set_index("step")
    rec("forecast.y.dsge", 100 * (np.exp(y["log_forecast"][HF] - last["y"]) - 1), f"dsge forecast change {ds.T} to {ds.T + HF}", "percent", f"{ds.T}-{ds.T + HF}")
    f.to_csv(OUT / f"forecast_{ORIGIN}.csv", index=False)
    for v in ("pmx_f", "pe_f"):               # the foreign price surge behind the import-price forecast
        rec(f"data.{v}_first_half", 100 * (np.exp(ds.levels[v][ds.T - 1] - ds.levels[v][ds.T - 3]) - 1),
            f"change in {v} (findsge/data.py)", "percent", f"{ds.T - 3}-{ds.T - 1}")
    # ------------------------------------------------ what the weakly identified choices matter
    sens = pd.read_csv(OUT / "sensitivity.csv")
    for r in sens.itertuples():
        rec(f"sens.{r.case}.{r.quantity}", r.value, f"{r.case}: {r.quantity} at the re-estimated posterior mode", r.units,
            series=[*SERIES, "PARTNERS_BIS_EER_M"] if "euro" in r.quantity else SERIES)
    figures(paths, res)


def figures(paths, res) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    names = {"demand_minus1": "World demand 1% lower", "euro_minus10": "Euro 10% weaker",
             "ecb_plus100bp": "ECB rate +1 pp, fading"}
    lab = {"y": "GDP", "x": "Export volume", "m": "Import volume", "pc": "Consumer prices"}
    fig, ax = plt.subplots(len(names), len(lab), figsize=(12, 7.5), sharex=True)
    t = np.arange(1, 41)
    for r, (nm, title) in enumerate(names.items()):
        for c, (v, l_) in enumerate(lab.items()):
            q, a = paths[nm][:, :40, VARS.index(v)], ax[r, c]
            a.fill_between(t, q[0], q[2], color="#2a6fbb", alpha=0.2, lw=0)
            a.plot(t, q[1], color="#2a6fbb", lw=2)
            a.axhline(0, color="#666", lw=0.8)
            a.spines[["top", "right"]].set_visible(False)
            if r == 0:
                a.set_title(l_, fontsize=11)
            if c == 0:
                a.set_ylabel(title, fontsize=10)
            if r == len(names) - 1:
                a.set_xlabel("quarters")
    fig.suptitle("Deviation from baseline, percent (median and 10th to 90th percentile)", fontsize=12)
    fig.tight_layout()
    fig.savefig(OUT / "fig_scenarios.png", dpi=150)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(8, 4.2))
    g = res.pivot(index="variable", columns="horizon", values="ratio").loc[["x", "m", "px", "pm"], list(GROUPS)]
    hz = {"nowcast": "1-2 quarters", "short": "3-5 quarters", "medium": "6-13 quarters"}
    for k, (h, col) in enumerate(zip(g.columns, ("#9ec5ea", "#2a6fbb", "#123a66"))):
        b = ax.bar(np.arange(4) + 0.26 * (k - 1), g[h], 0.24, color=col, label=f"{hz[h]} ahead")
        ax.bar_label(b, fmt="%.2f", fontsize=8, padding=3, zorder=5,
                     bbox={"facecolor": "white", "edgecolor": "none", "pad": 0.6})
    ax.axhline(1, color="#444", lw=1, zorder=3)
    ax.set_xticks(range(4), ["Export volume", "Import volume", "Export price", "Import price"])
    ax.set_ylabel("DSGE error / BVAR error")
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, fontsize=8, loc="upper left", ncol=3, bbox_to_anchor=(0, 1.12))
    fig.tight_layout()
    fig.savefig(OUT / "fig_backtest.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
