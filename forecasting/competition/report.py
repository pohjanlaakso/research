"""Round-1 results of the competition: runs the backtest for one window, scores it,
builds the real-time combination and records figures with datalayer.record.

Result ids (prefix comp.r1.<window>.):
  <target>.obs.last_level / .obs.last_yoy_pct           observed, latest quarter
  <target>.FINAL.<quarter>.<point|lo80|hi80>           live forecast (expanding only)
  <target>.<model>.<year>.growth_pct                    annual growth of annual means
  <target>.<model>.<group>.mase / .ratio                mean scaled loss, ratio to BENCH
  <target>.FINAL.<group>.cov80                           real-time 80 % interval coverage
  <target>.FINAL.members                                 members at the live origin (count)
  check.<model>.sum_log_forecast                         integrity sum of the CSV, read by
                                                         the analysis scripts
  settings.<...>                                        origins, steps, b3 fallbacks
"""
from __future__ import annotations

import os

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ[_k] = _v

import warnings  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from datalayer import record  # noqa: E402
from forecasting.competition.backtest import ROUND1, _start, run  # noqa: E402
from forecasting.competition.data import at_origin, full_data  # noqa: E402
from forecasting.competition.backtest import settings  # noqa: E402
from forecasting.competition.evaluate import FIT_RTOL, GROUPS, attach_outcomes, combine, group_loss  # noqa: E402
from forecasting.competition.models import TARGETS, e1  # noqa: E402

# Growth of annual means: rates near zero, from draws whose covariance needs the inverse of an
# ill-conditioned matrix (condition number about 1e11 at the live origin). With the same
# hyperparameters, processors still differ by up to 0.0003 percentage points, 4e-4 relative.
GROWTH_RTOL = 1e-3
FROM_DRAWS = ("B1", "B2", "B3", "C3", "FINAL")   # models that use B1's posterior draws
SUM_ATOL = 1e-3   # log points, absolute bound on each check sum of log forecasts
QNA = {"FI_EXP_VOL_SA": "FI_QNA_EXP_Q", "FI_EXP_VAL_SA": "FI_QNA_EXP_Q",
       "FI_IMP_VOL_SA": "FI_QNA_IMP_Q", "FI_IMP_VAL_SA": "FI_QNA_IMP_Q"}
INPUTS = ["FI_QNA_EXP_Q", "FI_QNA_IMP_Q", "FI_QNA_DEMAND_Q", "FI_TULLI_SITC1_HIST_M",
          "FI_TULLI_SITC1_M", "FI_PRICE_EXPIMP_M", "WORLD_CPB_WTM_M", "FIN_UNIDO_IIP_SA_M",
          *[f"{c}_UNIDO_IIP_SA_M" for c in ("DEU", "SWE", "USA", "NLD", "CHN", "NOR", "POL", "GBR")],
          "FI_BIS_EER_M", "BIS_EER_WEIGHTS_BROAD", "FI_NAIO_USE_BP_IMP_A", "FI_NAIO_USE_BP_TOTAL_A"]


def intervals(fin: pd.DataFrame, q=(0.1, 0.9), min_past=None) -> pd.DataFrame:
    """Real-time 80 % intervals for FINAL: quantiles of its own past log errors for the
    same target and step, using only outcomes published by the origin."""
    if min_past is None:
        min_past = int(settings()["combination"]["min_past_errors"])
    fin = fin.copy()
    fin["log_err"] = np.log(fin["outcome"]) - fin["log_forecast"]
    lo, hi = [], []
    for _, r in fin.iterrows():
        past = fin[(fin["target"] == r["target"]) & (fin["step"] == r["step"])
                   & (fin["period"] <= r["origin"]) & fin["log_err"].notna()]
        if len(past) >= min_past:
            a, b = np.quantile(past["log_err"], q)
            lo.append(r["forecast"] * np.exp(a)); hi.append(r["forecast"] * np.exp(b))
        else:
            lo.append(np.nan); hi.append(np.nan)
    fin["lo80"], fin["hi80"] = lo, hi
    return fin


def annual(levels: pd.Series) -> pd.Series:
    g = levels.groupby(levels.index.year)
    a = g.mean()[g.count() == 4]
    return (a / a.shift(1) - 1).dropna() * 100


def report(window: str, produced_by: str) -> dict:
    full = full_data()
    with warnings.catch_warnings(record=True) as caught:   # counted and printed, not hidden
        warnings.simplefilter("always")
        bt = run(window)
    counts = pd.Series([f"{w.category.__name__}: {str(w.message)[:80]}" for w in caught]).value_counts()
    if len(counts):
        print(f"warnings during the {window} backtest ({len(caught)}):")
        print(counts.head(15).to_string())
    sc = attach_outcomes(bt, full, start_of=lambda T: _start(window, T))
    fin = intervals(combine(sc))
    allsc = pd.concat([sc, fin.drop(columns=["members", "log_err", "lo80", "hi80"])], ignore_index=True)
    T = sc["origin"].max()
    pre = f"comp.r1.{window}."
    out = {"T": str(T)}

    def rec(rid, val, sid, transform, period, units, kind="model", rtol=FIT_RTOL):
        record(pre + rid, float(val), series_id=sid, transform=transform, period=period,
               produced_by=produced_by, units=units, kind=kind,
               rtol=rtol if kind == "model" else None)

    n_orig = sc[sc["outcome"].notna()]["origin"].nunique()
    rec("settings.origins_scored", n_orig, "FI_QNA_EXP_Q", "count of backtest origins with a published outcome",
        f"{sc['origin'].min()}-{T}", "origins", rtol=None)
    st = settings()
    for k, v, u in (("interval_level", 80, "%"),          # quantiles 0.1 / 0.9 in intervals()
                    ("horizon", st["backtest"]["steps"][1], "quarters"),
                    ("rolling_quarters", st["backtest"]["rolling_quarters"], "quarters"),
                    ("min_past_errors", st["combination"]["min_past_errors"], "forecasts")):
        rec(f"settings.{k}", v, "FI_QNA_EXP_Q", "setting (forecasting/competition/settings.toml)",
            str(T), u, rtol=None)
    for k, what in (("b3_fallbacks", "origins x sides where B3 fell back to B2"),
                    ("io_fallbacks", "origins with no published input-output table (import shares of one)"),
                    ("bis_fallbacks", "origins with no published BIS weights (equal partner weights)"),
                    ("b1_opt_failed", "origins where B1's hyperparameter optimiser reported failure"),
                    ("e1_nonconverged", "origins x targets where E1's likelihood maximisation did not converge")):
        rec(f"settings.{k}", bt.attrs.get(k, 0), INPUTS, what, f"{sc['origin'].min()}-{T}", "count",
            rtol=None)

    for m in ROUND1:
        s = float(bt[bt["model"] == m]["log_forecast"].sum())
        # integrity sum: an absolute bound of SUM_ATOL log points on the whole sum (so no single
        # row can move by more), not the relative model tolerance (code review 39, F1)
        rec(f"check.{m}.sum_log_forecast", s, INPUTS, f"sum of log forecasts in forecasts/competition/{window}.csv",
            f"{sc['origin'].min()}-{T}", "log points", rtol=SUM_ATOL / abs(s))

    ratios = {}
    for tgt, col in TARGETS.items():
        sid = QNA[tgt]
        lvl = np.exp(full.q[col].dropna())
        if window == "expanding":
            unit = "EUR million, reference-year 2015 prices" if "_VOL_" in tgt else "EUR million, current prices"
            rec(f"{tgt}.obs.last_level", lvl.loc[T], sid, "level, SA+WDA", str(T), unit, kind="observed")
            # settings [models.E1] report: trend standard errors at the live origin (filtered, not smoothed)
            _, e1fit = e1(at_origin(full, T), tgt, return_fit=True)
            names = list(e1fit.model.state_names)
            for st_name, label in (("level", "trend_level"), ("trend", "trend_slope")):
                k = names.index(st_name)
                rec(f"{tgt}.E1.{label}", e1fit.filtered_state[k, -1], INPUTS,
                    f"E1 filtered {st_name} state at the live origin", str(T),
                    "log level" if st_name == "level" else "log points per quarter")
                rec(f"{tgt}.E1.{label}_se", float(np.sqrt(e1fit.filtered_state_cov[k, k, -1])), INPUTS,
                    f"standard error of the E1 filtered {st_name} state at the live origin", str(T),
                    "log points" if st_name == "level" else "log points per quarter")
            rec(f"{tgt}.obs.last_yoy_pct", (lvl.loc[T] / lvl.loc[T - 4] - 1) * 100, sid, "yoy_pct", str(T), "%",
                kind="observed")
            live = fin[(fin["target"] == tgt) & (fin["origin"] == T)].sort_values("step")
            for _, r in live.iterrows():
                mem = r["members"].split("+")
                rec(f"{tgt}.FINAL.step{r['step']}.n_members", 0 if mem == ["BENCH"] else len(mem), INPUTS,
                    "round-1 models in the live combination (0 = benchmark only)", str(r["period"]), "count", rtol=None)
            for _, r in live.iterrows():
                for k in ("forecast", "lo80", "hi80"):
                    nm = "point" if k == "forecast" else k
                    rec(f"{tgt}.FINAL.{r['period']}.{nm}", r[k], INPUTS,
                        "real-time combination of round-1 models, level", str(r["period"]), unit)
            for m in ROUND1 + ["FINAL"]:
                d = allsc[(allsc["target"] == tgt) & (allsc["model"] == m) & (allsc["origin"] == T)]
                path = pd.concat([lvl, pd.Series(d["forecast"].to_numpy(), index=pd.PeriodIndex(d["period"], freq="Q"))])
                for y, g in annual(path).items():
                    if y >= T.year:
                        rec(f"{tgt}.{m}.{y}.growth_pct", g, INPUTS,
                            "growth of the annual mean; the origin year mixes observed and forecast quarters",
                            str(y), "%", rtol=GROWTH_RTOL if m in FROM_DRAWS else FIT_RTOL)
        bench = {}
        for m in ["BENCH"] + [x for x in ROUND1 if x != "BENCH"] + ["FINAL"]:
            for g, steps in GROUPS.items():
                # same sample as the DM tests: origins with every step of the group published
                v = float(group_loss(allsc, m, tgt, g).mean())
                if m == "BENCH":
                    bench[g] = v
                # ratio first: the claim linter backs a prose number with the first
                # result within 0.1 %, and the note quotes ratios, never raw MASE
                if m != "BENCH":
                    ratios[(tgt, m, g)] = v / bench[g]
                    rec(f"{tgt}.{m}.{g}.ratio", v / bench[g], INPUTS, "mase relative to BENCH",
                        f"origins {sc['origin'].min()}-{T}", "ratio")
                rec(f"{tgt}.{m}.{g}.mase", v, INPUTS, "mean scaled absolute error over the group's steps",
                    f"origins {sc['origin'].min()}-{T}", "ratio to in-sample naive MAE")
        f = fin[(fin["target"] == tgt) & fin["outcome"].notna() & fin["lo80"].notna()]
        for g, steps in GROUPS.items():
            ff = f[f["step"].isin(steps)]
            cov = ((ff["outcome"] >= ff["lo80"]) & (ff["outcome"] <= ff["hi80"])).mean() * 100
            rec(f"{tgt}.FINAL.{g}.cov80", cov, INPUTS, "share of outcomes inside the real-time 80 % interval",
                f"origins {sc['origin'].min()}-{T}", "%")
    # summary counts the report page prints (review rounds 7-13: every printed figure recorded)
    per = f"origins {sc['origin'].min()}-{T}"
    singles = [m for m in ROUND1 if m != "BENCH"]
    rec("summary.groups", len(TARGETS) * len(GROUPS), INPUTS, "targets x horizon groups", per, "count", rtol=None)
    rec("summary.final_below_bench_groups", sum(ratios[(t, "FINAL", g)] < 1 for t in TARGETS for g in GROUPS),
        INPUTS, "groups where the combination's mase ratio to BENCH is below 1", per, "count", rtol=None)
    rec("summary.export_single_below", sum(ratios[(t, m, g)] < 1 for t in ("FI_EXP_VOL_SA", "FI_EXP_VAL_SA")
                                           for m in singles for g in GROUPS),
        INPUTS, "export target x single model x group combinations with mase ratio below 1", per, "count",
        rtol=None)
    rec("summary.b3_worst_groups", sum(max(singles, key=lambda m: ratios[(t, m, g)]) == "B3"
                                       for t in TARGETS for g in GROUPS),
        INPUTS, "groups where B3 has the largest mase ratio among single models", per, "count", rtol=None)
    rec("summary.b3_max_ratio", max(ratios[(t, "B3", g)] for t in TARGETS for g in GROUPS), INPUTS,
        "largest B3 mase ratio to BENCH over groups", per, "ratio")
    lm = fin[fin["origin"] == T]["members"].tolist()
    rec("summary.live_bench_share_pct", 100 * sum(x == "BENCH" for x in lm) / len(lm), INPUTS,
        "share of live combination forecasts (targets x steps) that are the benchmark alone", str(T), "%",
        rtol=None)
    fin.drop(columns=["log_err"]).to_csv(bt_path(window).with_name(f"{window}_final.csv"), index=False,
                                         float_format="%.10g")
    return out


def bt_path(window: str):
    from forecasting.competition.backtest import OUT
    return OUT / f"{window}.csv"
