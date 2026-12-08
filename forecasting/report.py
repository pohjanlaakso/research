"""Figures and chart for one logged forecast round, for a research note.

    from forecasting.report import report
    report("2026-12-08_342d393c", produced_by="forecasts/reports/r2026-12-08_342d393c.py")

Everything is computed from the round's rows in forecasts/log.csv and from the input
vintages that round names (loaded from data/raw/ with checksums), never from the
currently pinned vintage, so a later promotion does not change these figures.

Writes with datalayer.record (prefix `fc.<run_id>.`):
  observed ([OBS], kind observed), per target:
    obs.last_level             level in the origin quarter
    obs.last_yoy_pct           origin quarter vs same quarter a year earlier, %
    obs.<year>.growth_pct      annual growth of the annual mean, years fully observed
  model ([MODEL], kind model), per target:
    <model>.<quarter>.<point|lo80|hi80|lo95|hi95>   (ensemble only, from the log)
    <model>.<year>.growth_pct  annual growth of the annual mean, every model; the
                               origin year mixes observed and forecast quarters
    spread.<year>.growth_pp    max - min annual growth across the six models
    bt.<model>.h<h>.<mase|cov80|cov95|rel_rmse|dm_p>  rolling-origin backtest on the
                               round's vintage, h in REPORT_H, plus .n
    bt.<model>.avg.<mase|cov80>  mean over horizons 1..13
    params.<model>.<name>      fitted parameters at the origin (log levels)
  shared: settings.<...> (interval levels, horizon count, backtest origins).
Chart: a 2x2 PNG of history, ensemble median and 80% / 95% bands.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from datalayer import record  # noqa: E402
from datalayer.load import load_vintage  # noqa: E402
from features import build, load_specs  # noqa: E402
from forecasting.metrics import summarise  # noqa: E402
from forecasting.models import ALL, ENSEMBLE, forecast, mase_scale  # noqa: E402
from forecasting.targets import load_targets  # noqa: E402

LOG = ROOT / "forecasts" / "log.csv"
FIRST_ORIGIN = "2012Q4"
REPORT_H = (1, 4, 8, 13)
# Results from MLE fits (backtest metrics, fitted parameters) differ in their last digits
# across CPUs even with OpenBLAS pinned (seen up to 1e-4 relative on CI runners, in DM
# p-values). They are recorded with this recompute tolerance; everything read from the
# log or the data stays exact. See datalayer.record(rtol=...).
FIT_RTOL = 1e-3
BOUNDS = ("point", "lo80", "hi80", "lo95", "hi95")


def round_rows(run_id: str) -> pd.DataFrame:
    log = pd.read_csv(LOG, dtype={"run_id": str})
    rows = log[log["run_id"] == run_id]
    if rows.empty:
        raise SystemExit(f"run {run_id} not in {LOG}")
    return rows


def vintages(rows: pd.DataFrame) -> dict[str, str]:
    (v,) = rows["input_vintages"].unique()
    return dict(x.split("@") for x in v.split(";"))


def history(target: dict, vint: dict[str, str], specs: dict) -> pd.Series:
    sp = specs[target["feature"]]
    frame = load_vintage(sp["input"], vint[sp["input"]])
    return build(target["feature"], specs, frame=frame).dropna()


def annual_growth(q: pd.Series) -> pd.Series:
    """Growth (%) of the annual mean, for years with all four quarters."""
    g = q.groupby(q.index.year)
    a = g.mean()[g.count() == 4]
    return (a / a.shift(1) - 1).dropna() * 100


def backtest(y: pd.Series, name: str, horizon: int) -> pd.DataFrame:
    rows = []
    origins = [p for p in y.index if pd.Period(FIRST_ORIGIN, freq="Q") <= p < y.index[-1]]
    for o in origins:
        train = y.loc[:o]
        periods = pd.period_range(o + 1, periods=horizon, freq="Q")
        fc = forecast(train, periods, ALL)
        scale, last = mase_scale(train), float(train.iloc[-1])
        for m, f in fc.items():
            for p, r in f.iterrows():
                rows.append({"target": name, "model": m, "origin_period": str(o),
                             "horizon": (p - o).n, **r.to_dict(), "scale": scale,
                             "last": last, "actual": y.get(p, float("nan"))})
    return summarise(pd.DataFrame(rows))


def fitted_params(y: pd.Series) -> dict[str, dict[str, float]]:
    """Parameters of each model fitted on log levels at the origin (as forecast() fits
    them): ARIMA-family via statsmodels state-space MLE, ETS(A,Ad,N) via its MLE."""
    import warnings
    from statsmodels.tsa.exponential_smoothing.ets import ETSModel
    from forecasting.models import _arima

    x = np.log(y.to_numpy(dtype=float))
    out = {}
    for m, order, trend in (("naive", (0, 1, 0), "n"), ("drift", (0, 1, 0), "t"),
                            ("arima", (1, 1, 1), "t")):
        r = _arima(x, order, trend, 1)
        out[m] = dict(zip(r.param_names, map(float, r.params)))
    fits = {pp: _arima(x, (pp, 1, 0), "t", 1) for pp in range(1, 5)}
    best = min(fits, key=lambda k: fits[k].aic)
    out["ar"] = dict(zip(fits[best].param_names, map(float, fits[best].params)), p=best,
                     **{f"aic_p{k}": float(v.aic) for k, v in fits.items()})
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = ETSModel(pd.Series(x), error="add", trend="add", damped_trend=True).fit(disp=False)
    out["ets"] = dict(zip(r.param_names, map(float, r.params)), sigma2=float(r.mse))
    return out


def report(run_id: str, produced_by: str, chart: Path | None = None) -> dict:
    rows = round_rows(run_id)
    vint = vintages(rows)
    targets, _ = load_targets()
    specs = load_specs()
    p = f"fc.{run_id}."
    origin = rows["origin_period"].iloc[0]
    periods = sorted(rows["target_period"].unique())
    horizon = len(periods)
    span = f"{periods[0]}-{periods[-1]}"
    out = {}

    def rec(rid, value, sid, transform, period, units=None, kind="model"):
        fitted = ".bt." in rid or ".params." in rid
        out[p + rid] = record(p + rid, float(value), series_id=sid, transform=transform,
                              period=period, produced_by=produced_by, units=units, kind=kind,
                              rtol=FIT_RTOL if fitted else None)

    sid0 = sorted(vint)[0]
    rec("settings.level_inner", 80, sid0, "nominal coverage of the inner interval, %",
        span, units="%")
    rec("settings.level_outer", 95, sid0, "nominal coverage of the outer interval, %",
        span, units="%")
    rec("settings.horizon", horizon, sid0, "number of target quarters in the round",
        span, units="quarters")

    hist, fan, bt_n = {}, {}, None
    for name, t in targets.items():
        sid = specs[t["feature"]]["input"]
        sel = specs[t["feature"]].get("select", {})
        sdesc = ", ".join(f"{k}={v}" for k, v in sel.items())
        y = history(t, vint, specs)
        if str(y.index[-1]) != origin:
            raise SystemExit(f"{name}: last observation {y.index[-1]} != origin {origin}")
        hist[name] = y
        o = y.index[-1]
        u = "EUR million"
        rec(f"{name}.obs.last_level", y.iloc[-1], sid, f"level ({sdesc})", str(o), u,
            kind="observed")
        rec(f"{name}.obs.last_yoy_pct", (y.iloc[-1] / y[o - 4] - 1) * 100, sid,
            f"growth on the same quarter a year earlier, % ({sdesc})", str(o), "%",
            kind="observed")
        for yr, g in annual_growth(y).items():
            if yr >= o.year - 2:
                rec(f"{name}.obs.{yr}.growth_pct", g, sid,
                    f"growth of annual mean of quarterly levels, % ({sdesc})", str(yr), "%",
                    kind="observed")

        for m, prm in fitted_params(y).items():
            for k, val in prm.items():
                rec(f"{name}.params.{m}.{k.replace('.', '_')}", val, sid,
                    f"{m} parameter {k}, fitted on log levels up to the origin", str(o),
                    "parameter")

        r = rows[rows["target"] == name]
        e = r[r["model"] == ENSEMBLE].set_index("target_period")
        fan[name] = e
        for q, row in e.iterrows():
            for b in BOUNDS:
                rec(f"{name}.{ENSEMBLE}.{q}.{b}", row[b], sid,
                    f"forecast {b} (median or interval bound), levels, round {run_id}", q, u)
        growth = {}
        for m, g in r.groupby("model"):
            path = pd.concat([y, pd.Series(g["point"].to_numpy(),
                                           index=pd.PeriodIndex(g["target_period"], freq="Q"))])
            ag = annual_growth(path)
            growth[m] = ag[ag.index >= o.year]
            for yr, v in growth[m].items():
                rec(f"{name}.{m}.{yr}.growth_pct", v, sid,
                    f"growth of annual mean, observed quarters + {m} point forecasts, %",
                    str(yr), "%")
        gdf = pd.DataFrame(growth)
        for yr, row in gdf.iterrows():
            rec(f"{name}.spread.{yr}.growth_pp", row.max() - row.min(), sid,
                "max - min annual growth across models, percentage points", str(yr), "pp")

        bt = backtest(y, name, horizon)
        origins_span = f"origins {FIRST_ORIGIN}-{o - 1}"
        for _, b in bt.iterrows():
            if b["horizon"] in REPORT_H:
                k = f"{name}.bt.{b['model']}.h{b['horizon']}"
                rec(f"{k}.mase", b["mase"], sid, "MASE, rolling-origin backtest", origins_span, "ratio")
                rec(f"{k}.cov80", b["cov80"] * 100, sid, "share of actuals inside the 80% interval, %", origins_span, "%")
                rec(f"{k}.cov95", b["cov95"] * 100, sid, "share of actuals inside the 95% interval, %", origins_span, "%")
                rec(f"{k}.rel_rmse", b["rel_rmse_vs_naive"], sid, "RMSE relative to naive", origins_span, "ratio")
                if b["model"] != "naive" and np.isfinite(b["dm_p_vs_naive"]):
                    rec(f"{k}.dm_p", b["dm_p_vs_naive"], sid,
                        "Diebold-Mariano p-value vs naive (HLN-corrected)", origins_span, "p")
                rec(f"{k}.n", b["n"], sid, "number of backtest forecasts", origins_span, "count")
        for m, g in bt.groupby("model"):
            rec(f"{name}.bt.{m}.avg.mase", g["mase"].mean(), sid,
                "MASE, mean over horizons 1..13, rolling-origin backtest", origins_span, "ratio")
            rec(f"{name}.bt.{m}.avg.cov80", g["cov80"].mean() * 100, sid,
                "80% interval coverage, mean over horizons 1..13, %", origins_span, "%")
        bt_n = bt.loc[bt["horizon"] == 1, "n"].iloc[0]
    rec("settings.backtest_origins", bt_n, sid0, "number of backtest origins",
        f"{FIRST_ORIGIN}-{pd.Period(origin, freq='Q') - 1}", units="count")
    if chart:
        draw(hist, fan, targets, run_id, chart)
    return out


def draw(hist: dict, fan: dict, targets: dict, run_id: str, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ink, ink2, grid, blue = "#191919", "#666666", "#e6e6e6", "#257de0"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9,
                         "axes.edgecolor": ink2, "axes.labelcolor": ink2,
                         "xtick.color": ink2, "ytick.color": ink2,
                         "svg.hashsalt": run_id})
    order = ["FI_EXP_VOL_SA", "FI_IMP_VOL_SA", "FI_EXP_VAL_SA", "FI_IMP_VAL_SA"]
    titles = {"FI_EXP_VOL_SA": "Exports, volume (2015 prices)",
              "FI_IMP_VOL_SA": "Imports, volume (2015 prices)",
              "FI_EXP_VAL_SA": "Exports, current prices",
              "FI_IMP_VAL_SA": "Imports, current prices"}
    fig, axes = plt.subplots(2, 2, figsize=(10, 6.4), sharex=True)
    for ax, name in zip(axes.flat, order):
        y = hist[name]
        y = y[y.index >= pd.Period("2015Q1", freq="Q")]
        e = fan[name]
        xq = pd.PeriodIndex(e.index, freq="Q")
        xh = y.index.to_timestamp(how="end")
        xf = np.concatenate([[xh[-1]], xq.to_timestamp(how="end")])
        last = y.iloc[-1]
        lo95, hi95 = np.r_[last, e["lo95"]], np.r_[last, e["hi95"]]
        lo80, hi80 = np.r_[last, e["lo80"]], np.r_[last, e["hi80"]]
        pt = np.r_[last, e["point"]]
        ax.fill_between(xf, lo95 / 1e3, hi95 / 1e3, color=blue, alpha=0.13, lw=0,
                        label="95% interval")
        ax.fill_between(xf, lo80 / 1e3, hi80 / 1e3, color=blue, alpha=0.28, lw=0,
                        label="80% interval")
        ax.plot(xh, y.to_numpy() / 1e3, color=ink, lw=1.6, label="Observed")
        ax.plot(xf, pt / 1e3, color=blue, lw=2, label="Ensemble median")
        ax.set_title(titles[name], loc="left", color=ink, fontsize=10)
        ax.grid(axis="y", color=grid, lw=0.8)
        ax.set_axisbelow(True)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.set_ylabel("EUR bn per quarter")
    axes[0, 0].legend(frameon=False, loc="upper left", fontsize=8)
    fig.suptitle(f"Finland: exports and imports of goods and services, SA+WDA. "
                 f"Forecast round {run_id}", x=0.01, ha="left", color=ink, fontsize=11)
    fig.text(0.01, 0.005, "Source: Statistics Finland quarterly national accounts; "
             "forecast: equal-weight ensemble of univariate models (model output).",
             color=ink2, fontsize=7.5)
    fig.tight_layout(rect=(0, 0.02, 1, 0.97))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, metadata={"Software": None})
    plt.close(fig)
