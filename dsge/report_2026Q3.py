#!/usr/bin/env python3
"""Trade DSGE results at forecast origin 2026Q3, from the saved posterior.

    python dsge/report_2026Q3.py

Reads dsge/output/posterior_2026Q3.npz (written by dsge/estimate_2026Q3.py; refuses it
if the model code or the data vintages changed since) and the BVAR baseline
(B1-CPB-L2, forecasts/competition/r3b_expanding.csv). Writes the tables and figures in
dsge/output/ and records every figure the note quotes as results dsge.* (kind model).
Offline and deterministic given the saved draws.
"""
import os
import sys
from pathlib import Path

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ[_k] = _v

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import textwrap  # noqa: E402
import tomllib  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import datalayer  # noqa: E402
from dsge import analysis as A  # noqa: E402
from dsge import estimate as E  # noqa: E402
from dsge import model as Mo  # noqa: E402
from dsge.data import dataset  # noqa: E402
from dsge.meta import SERIES, fingerprint  # noqa: E402

ORIGIN = "2026Q3"
H = 13                      # 2026Q4-2029Q4, the BVAR's horizon (Q4 of year + 3)
NDRAW = 200                 # posterior draws used for bands (evenly spaced)
OUT = ROOT / "dsge" / "output"
POST = OUT / f"posterior_{ORIGIN}"
PRODUCED_BY = "dsge/report_2026Q3.py"
RTOL = 1e-6
FOREIGN_SCEN_SHOCKS = Mo.FOREIGN_SHOCKS


def rec(rid: str, value: float, transform: str, units: str, period: str = ORIGIN) -> None:
    datalayer.record(f"dsge.{rid}", float(value), series_id=SERIES, transform=transform,
                     period=period, produced_by=PRODUCED_BY, units=units, kind="model", rtol=RTOL)


def scenarios() -> list[A.Scenario]:
    """Scenario definitions. Foreign scenarios hold all six foreign variables: the one
    named moves, the other five stay at baseline (ceteris paribus external assumptions).
    Model variables are logs, so an x% change is entered as log(1 + x/100)."""
    def foreign(name, desc, var, path):
        paths = {v: np.zeros(H) for v in A.FOREIGN_LEVELS}
        paths[var] = np.asarray(path, float)
        return A.Scenario(name, desc, paths, FOREIGN_SCEN_SHOCKS)
    lvl = np.ones(H)
    four = np.r_[np.ones(4), np.zeros(H - 4)]
    eight = np.r_[np.ones(8), np.zeros(H - 8)]
    def typical(name, desc, var, path):
        return A.Scenario(name, desc, {var: np.asarray(path, float)}, FOREIGN_SCEN_SHOCKS)
    return [
        foreign("fdem_minus1", "foreign demand 1% lower, permanently", "ystar", np.log(0.99) * lvl),
        foreign("energy_plus20", "energy price (USD) 20% higher for four quarters", "pe_usd", np.log(1.20) * four),
        foreign("euro_plus5", "euro 5% stronger against the dollar, permanently", "e", np.log(1.05) * lvl),
        A.Scenario("foreign_prices_plus5", "competitors' and suppliers' export prices (USD) 5% higher, permanently",
                   {**{v: np.zeros(H) for v in A.FOREIGN_LEVELS},
                    "pcx_usd": np.log(1.05) * lvl, "pmx_usd": np.log(1.05) * lvl}, FOREIGN_SCEN_SHOCKS),
        foreign("ecb_plus100bp", "ECB three-month rate 1 percentage point higher for eight quarters",
                "i", 0.01 / 4 * eight),
        A.Scenario("wages_plus1", "wages 1% higher (one-off wage shock)",
                   {"w": np.r_[np.log(1.01), np.full(H - 1, np.nan)]}, ["e_w"]),
        typical("energy_plus20_typical", "energy price (USD) 20% higher for four quarters, other foreign variables move as they typically do with energy",
                "pe_usd", np.log(1.20) * four),
        typical("euro_plus5_typical", "euro 5% stronger against the dollar, other foreign variables move as they typically do with the euro",
                "e", np.log(1.05) * lvl),
    ]


def run_scen(ss, sc):
    if any(np.isnan(np.asarray(p, float)).any() for p in sc.paths.values()):
        # one-off shock sized so that the variable moves by the first value on impact
        v, s = next(iter(sc.paths)), sc.by[0]
        unit = A.irf(ss, s, 1.0, H)[v].iloc[0]
        return A.irf(ss, s, sc.paths[v][0] / unit, H)
    return A.run_scenario(ss, sc, H)


def main() -> None:
    meta = tomllib.loads(POST.with_suffix(".meta.toml").read_text())
    now = fingerprint(ORIGIN)
    for k in ("code_sha256", "vintages"):
        if meta[k] != now[k]:
            raise SystemExit(f"saved posterior is stale ({k} changed): rerun dsge/estimate_{ORIGIN}.py")
    z = np.load(POST.with_suffix(".npz"))
    mode, draws = z["mode"], z["draws"]
    pick = draws[np.linspace(0, len(draws) - 1, NDRAW).round().astype(int)]
    ds = dataset(ORIGIN)
    post = E.Posterior(ds)
    pm = Mo.unpack(mode)
    ss = A.ss_for(mode, post)

    # ---------------------------------------------------------------- settings, data
    rec("settings.horizon", H, "quarters after the origin", "quarters")
    rec("settings.n_obs", len(post.obs_names), "count of observed series", "count")
    rec("settings.n_shocks", len(ss.shocks), "count of structural shocks", "count")
    rec("settings.n_estimated", len(Mo.NAMES), "count of estimated parameters", "count")
    rec("settings.n_trade_params", len(Mo.TRADE_PARAMS), "count of estimated trade-block parameters", "count")
    named = [v for v in ss.names if not v.startswith("E:")]
    rec("settings.n_vars", len(named), "count of model variables (without expectation auxiliaries)", "count")
    rec("settings.draws_kept", len(draws), "posterior draws kept after burn-in and thinning", "count")
    rec("settings.draws_used", NDRAW, "posterior draws used for bands", "count")
    rec("settings.acceptance", float(z["acceptance"]), "random-walk Metropolis acceptance rate", "share")
    rec("settings.io_year", ds.calib["io_year"], "year of the input-output table used", "year")
    for k in ("lambda", "sT", "alpha_m", "alpha_N", "sX", "omega_c"):
        rec(f"calib.{k}", ds.calib[k], "calibrated from the Eurostat use table for imports", "share")
    for k, v in ds.calib["shares"].items():
        rec(f"calib.share_{k}", v, "in-window mean nominal share of GDP", "share")
    rec("calib.beta", ds.calib["beta"], "discount factor from the in-window mean real rate", "factor")
    rec("calib.rbar", ds.calib["rbar"] * 400, "in-window mean real rate, annualised", "percent")

    # ---------------------------------------------------------------- parameters
    rows = []
    for j, n in enumerate(Mo.NAMES):
        q10, q50, q90 = np.quantile(draws[:, j], [0.1, 0.5, 0.9])
        P = Mo.PARAMS[j]
        rows.append({"parameter": n, "prior": P[1], "prior_mean": P[2], "prior_sd": P[3],
                     "mode": mode[j], "median": q50, "q10": q10, "q90": q90})
        for lab, val in (("mode", mode[j]), ("median", q50), ("q10", q10), ("q90", q90),
                         ("prior_mean", P[2]), ("prior_sd", P[3])):
            rec(f"param.{n}.{lab}", val, (f"{lab.replace('_', ' ')} of {n}" if lab.startswith("prior")
                                           else f"posterior {lab} of {n}"), "parameter")
    pd.DataFrame(rows).to_csv(OUT / "parameters.csv", index=False)
    rec("fit.logpost_mode", float(z["logpost_mode"]), "log posterior at the mode", "log density")
    # convergence: first-third vs last-third means of the kept draws (Geweke-type z with
    # batch-means standard errors, 20 batches per third, for autocorrelated draws)
    a_, b_ = draws[: len(draws) // 3], draws[-len(draws) // 3:]

    def bm_var(x, nb=20):
        x = x[: len(x) // nb * nb].reshape(nb, -1, x.shape[1]).mean(1)
        return x.var(0, ddof=1) / nb
    zg = (a_.mean(0) - b_.mean(0)) / np.sqrt(bm_var(a_) + bm_var(b_))
    rec("diag.max_abs_z", float(np.abs(zg).max()), "largest first-third vs last-third z statistic over parameters (batch-means standard errors)", "z")
    rec("diag.n_abs_z_above_2", float((np.abs(zg) > 2).sum()), "parameters with that |z| above 2", "count")

    # ---------------------------------------------------------------- variance decomposition
    fe = {}
    for v in ("x", "m", "px", "pm", "y"):
        shares_ = np.array([A.fevd(A.ss_for(t, post), v, H)["foreign (all six)"] for t in pick])
        fe[v] = np.quantile(shares_, [0.1, 0.5, 0.9])
        for lab, val in zip(("q10", "median", "q90"), fe[v]):
            rec(f"fevd.{v}.foreign.{lab}", val * 100, f"share of {H}-quarter forecast-error variance of {v} from the six foreign shocks", "percent")
    fev_mode = pd.DataFrame({v: A.fevd(ss, v, H) for v in ("x", "m", "px", "pm", "y")})
    fev_mode.to_csv(OUT / "fevd_mode.csv")

    # ---------------------------------------------------------------- scenarios
    tables = []
    for sc in scenarios():
        res = np.array([A.horizon_table(run_scen(A.ss_for(t, post), sc)).to_numpy() for t in pick])
        base = A.horizon_table(run_scen(ss, sc))
        q = np.quantile(res, [0.1, 0.5, 0.9], axis=0)
        # medians first, then the bands, so a figure is matched to its own median first
        for k, lab in ((1, "median"), (0, "q10"), (2, "q90")):
            for i, var in enumerate(base.index):
                for j, col in enumerate(base.columns):
                    units = "percentage points of GDP" if var == "nx" else "percent deviation from baseline"
                    if col == "cumulative":
                        units = "sum of quarterly deviations (" + units + ")"
                    rec(f"scen.{sc.name}.{var}.{col}.{lab}", q[k, i, j], sc.description, units)
        for i, var in enumerate(base.index):
            for j, col in enumerate(base.columns):
                tables.append({"scenario": sc.name, "description": sc.description, "variable": var,
                               "horizon": col, "median": q[1, i, j], "q10": q[0, i, j], "q90": q[2, i, j]})
    pd.DataFrame(tables).to_csv(OUT / "scenarios.csv", index=False)

    # ---------------------------------------------------------------- BVAR cross-check
    bv = pd.read_csv(ROOT / "forecasts/competition/r3b_expanding.csv")
    bv = bv[(bv.origin == ORIGIN) & (bv.model == "B1-CPB-L2")]
    lv = bv.pivot(index="period", columns="target", values="log_forecast").rename(columns=A.BVAR_MAP)
    lv.index = pd.PeriodIndex(lv.index, freq="Q")
    lv = lv.sort_index()[["x", "m", "px", "pm"]]
    expect = pd.period_range(pd.Period(ORIGIN, freq="Q") + 1, periods=H, freq="Q")
    if not lv.index.equals(expect):
        raise SystemExit(f"BVAR paths must cover {expect[0]}..{expect[-1]}")
    fut = A.bvar_obs(post, lv)

    # check 3: unconditional DSGE forecast vs BVAR (cumulative change to the horizon end)
    uc = A.unconditional_forecast(ss, post, H)
    last = ds.levels.iloc[-1]
    paths = {}
    for v in ("x", "m", "px", "pm"):
        dpath = A.to_levels(post, uc, v, H)
        paths[v] = pd.DataFrame({"dsge": dpath, "bvar": lv[v].to_numpy()}, index=lv.index)
        g_d = (dpath[-1] - last[v]) * 100
        g_b = (lv[v].iloc[-1] - last[v]) * 100
        rec(f"cross.uncond.{v}.dsge", g_d, f"cumulative log change {ORIGIN} to the horizon end x 100, DSGE unconditional mean forecast", "percent (log points)", str(lv.index[-1]))
        rec(f"cross.uncond.{v}.bvar", g_b, f"cumulative log change {ORIGIN} to the horizon end x 100, B1-CPB-L2 median forecast", "percent (log points)", str(lv.index[-1]))
        rec(f"cross.uncond.{v}.gap", g_b - g_d, "BVAR minus DSGE, cumulative log change to the horizon end", "percentage points (log)", str(lv.index[-1]))
        q1 = str(lv.index[0])                 # how much of the gap opens in the first quarter
        f_d, f_b = (dpath[0] - last[v]) * 100, (lv[v].iloc[0] - last[v]) * 100
        rec(f"cross.uncond.{v}.q1_dsge", f_d, f"log change {ORIGIN} to the first forecast quarter x 100, DSGE unconditional mean forecast", "percent (log points)", q1)
        rec(f"cross.uncond.{v}.q1_bvar", f_b, f"log change {ORIGIN} to the first forecast quarter x 100, B1-CPB-L2 median forecast", "percent (log points)", q1)
        rec(f"cross.uncond.{v}.later_gap", (g_b - f_b) - (g_d - f_d), "BVAR minus DSGE, cumulative log change from the first forecast quarter to the horizon end", "percentage points (log)", f"{q1}-{lv.index[-1]}")
    pd.concat(paths, axis=1).to_csv(OUT / "dsge_vs_bvar_paths.csv")

    # check 2: shocks the DSGE needs to reproduce the BVAR baseline
    st_c, sh_c = A.condition(ss, post, fut)
    zc = A.standardised(ss, sh_c).loc[lv.index]
    zs = zc.drop(columns=Mo.FOREIGN_SHOCKS)
    zs["foreign (combined)"] = np.sqrt((zc[Mo.FOREIGN_SHOCKS] ** 2).sum(axis=1) / len(Mo.FOREIGN_SHOCKS))
    zs.to_csv(OUT / "implied_shocks_mode.csv")
    st_h, sh_h = A.condition(ss, post, fut.iloc[:0])
    seen = ~ds.obs["x"].isna().to_numpy()          # in-sample quarters with domestic data
    seen[: E.BURN] = False
    zh = A.standardised(ss, sh_h)[seen]
    for s in ["e_x", "e_m", "e_px", "e_pm"]:
        rec(f"cross.implied.{s}.mean", zc[s].mean(), "mean standardised implied shock over the BVAR horizon", "standard deviations", "2026Q4-2029Q4")
        rec(f"cross.implied.{s}.rms", np.sqrt((zc[s] ** 2).mean()), "root mean square standardised implied shock over the BVAR horizon", "standard deviations", "2026Q4-2029Q4")
        rec(f"cross.implied.{s}.hist_rms", np.sqrt((zh[s] ** 2).mean()), "root mean square standardised smoothed shock in sample", "standard deviations", "2001Q2-2026Q3")
    yc = (st_c.loc[lv.index[-1], "ystar"] - uc["ystar"].iloc[-1]) * 100
    rec("cross.implied.ystar_end", yc, "foreign demand at the horizon end when the DSGE is conditioned on the BVAR path, minus its own unconditional forecast", "percent (log points)", str(lv.index[-1]))
    for s in ["e_x", "e_m"]:
        k = int(np.argmax(np.abs(zc[s].to_numpy())))
        rec(f"cross.implied.{s}.max", zc[s].iloc[k], "largest standardised implied shock over the BVAR horizon", "standard deviations", str(zc.index[k]))
    implaus = float((zc ** 2).to_numpy().mean())
    implaus_h = float((zh ** 2).to_numpy().mean())
    # like-for-like: in sample with only the four BVAR variables observed, as over the horizon
    _, sh_4 = A.condition(ss, post, fut.iloc[:0], sample_cols=list(fut.columns))
    z4 = A.standardised(ss, sh_4)[seen]
    implaus_4 = float((z4 ** 2).to_numpy().mean())
    rec("cross.implausibility_hist4", implaus_4, "mean squared standardised smoothed shock, all shocks, in sample, only exports, imports and their prices observed", "index (1 = typical)", "2001Q2-2026Q3")
    rec("cross.implausibility_ratio", implaus / implaus_4, "implausibility index over the BVAR horizon relative to the like-for-like in-sample index", "ratio")
    for s in ["e_x", "e_m", "e_px", "e_pm"]:
        rec(f"cross.implied.{s}.hist4_rms", np.sqrt((z4[s] ** 2).mean()), "root mean square standardised smoothed shock in sample, only exports, imports and their prices observed", "standard deviations", "2001Q2-2026Q3")
    rec("cross.implausibility", implaus, "mean squared standardised implied shock, all shocks, BVAR horizon", "index (1 = typical)", "2026Q4-2029Q4")
    rec("cross.implausibility_hist", implaus_h, "mean squared standardised smoothed shock, all shocks, in sample", "index (1 = typical)", "2001Q2-2026Q3")
    # band for the implausibility index over posterior draws
    ib = []
    for t in pick[:: max(1, NDRAW // 50)]:
        s2 = A.ss_for(t, post)
        _, shd = A.condition(s2, post, fut)
        ib.append(float((A.standardised(s2, shd).loc[lv.index] ** 2).to_numpy().mean()))
    for lab, val in zip(("q10", "median", "q90"), np.quantile(ib, [0.1, 0.5, 0.9])):
        rec(f"cross.implausibility.{lab}", val, "implausibility index over posterior draws", "index (1 = typical)", "2026Q4-2029Q4")

    # check 1: equilibrium gaps at the horizon end under the BVAR path vs in sample
    gaps_c = A.equilibrium_gaps(st_c, pm, ds.calib)
    gaps_h = A.equilibrium_gaps(st_h, pm, ds.calib)[seen]
    end = lv.index[-1]
    for v in ("x", "px", "pm", "m"):
        g = gaps_c.loc[end, v] * 100
        pct = float((np.abs(gaps_h[v] * 100) < abs(g)).mean() * 100)
        rec(f"cross.gap.{v}.end", g, "distance from the long-run target at the horizon end under the BVAR path", "percent (log points)", str(end))
        rec(f"cross.gap.{v}.now", gaps_c.loc[pd.Period(ORIGIN, freq="Q"), v] * 100, "distance from the long-run target at the origin", "percent (log points)", ORIGIN)
        rec(f"cross.gap.{v}.hist_sd", gaps_h[v].std() * 100, "in-sample standard deviation of the distance from the long-run target", "percent (log points)", "2001Q2-2026Q3")
        rec(f"cross.gap.{v}.end_pctile", pct, "share of in-sample quarters with a smaller absolute gap than at the horizon end", "percent")
    gaps_c.loc[lv.index].to_csv(OUT / "equilibrium_gaps_bvar.csv")

    figures(post, ss, paths, zs, pick)


def figures(post, ss, paths, zs, pick) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    names = {"x": "Export volume", "m": "Import volume", "px": "Export price", "pm": "Import price"}
    fig, ax = plt.subplots(2, 2, figsize=(9, 6), sharex=True)
    for a, v in zip(ax.ravel(), ("x", "m", "px", "pm")):
        hist = post.ds.levels[v].iloc[-12:]
        a.plot(hist.index.to_timestamp(), np.exp(hist - hist.iloc[-1]) * 100, color="0.3", lw=1.5, label="data")
        p = paths[v]
        base = post.ds.levels[v].iloc[-1]
        a.plot(p.index.to_timestamp(), np.exp(p["bvar"] - base) * 100, color="#1f5fa8", lw=1.8, label="BVAR (B1-CPB-L2)")
        a.plot(p.index.to_timestamp(), np.exp(p["dsge"] - base) * 100, color="#c8553d", lw=1.8, ls="--", label="DSGE (unconditional)")
        a.set_title(names[v], fontsize=10)
        a.axhline(100, color="0.8", lw=0.8)
        a.grid(alpha=0.3)
    ax[0, 0].legend(fontsize=8, frameon=False)
    fig.suptitle(f"Index, {ORIGIN} = 100", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / "fig_dsge_vs_bvar.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 4))
    cols = ["e_x", "e_m", "e_px", "e_pm", "foreign (combined)"]
    lab = {"e_x": "export market share", "e_m": "import preference", "e_px": "export price markup",
           "e_pm": "import price markup", "foreign (combined)": "foreign (RMS of six)"}
    for c in cols:
        ax.plot(zs.index.to_timestamp(), zs[c], marker="o", ms=3, lw=1.3, label=lab[c])
    ax.axhspan(-1, 1, color="0.9", zorder=0)
    ax.axhline(0, color="0.5", lw=0.8)
    ax.set_ylabel("standard deviations")
    ax.set_title("Shocks the DSGE needs to reproduce the BVAR baseline (shaded: within one s.d.)", fontsize=10)
    ax.legend(fontsize=8, frameon=False, ncol=3)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(OUT / "fig_implied_shocks.png", dpi=150)
    plt.close(fig)

    sc = pd.read_csv(OUT / "scenarios.csv")
    fig, axs = plt.subplots(2, 4, figsize=(14, 6.5))
    for a, (name, g) in zip(axs.ravel(), sc.groupby("scenario", sort=False)):
        g = g[(g.horizon == "first_year") & g.variable.isin(["x", "m", "px", "pm", "y"])]
        a.bar(g.variable, g["median"], color="#1f5fa8")
        a.errorbar(g.variable, g["median"], yerr=[g["median"] - g.q10, g.q90 - g["median"]], fmt="none", ecolor="0.2", lw=1)
        a.axhline(0, color="0.5", lw=0.8)
        a.set_title(textwrap.fill(g.description.iloc[0], 42), fontsize=8)
        a.grid(alpha=0.3, axis="y")
    fig.suptitle("First-year average deviation from baseline, percent (bars: posterior median; lines: 10th-90th percentile)", fontsize=9)
    fig.tight_layout()
    fig.savefig(OUT / "fig_scenarios.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
