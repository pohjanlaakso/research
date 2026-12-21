"""Round two scores and combination, from the committed backtest CSVs (settings_r2.toml).

    from forecasting.competition.report_r2 import report_r2
    report_r2("expanding", produced_by="forecasts/competition/r2_expanding.py")

Reads forecasts/competition/<window>.csv (round one), r2_<window>.csv (A2, A3, F1-F3,
run locally), c1/C1_<window>.csv and c2/<CODE>_<window>.csv (run in GitHub Actions) where
present. Each CSV must match the check sums in its meta file (it is the file its run
wrote). Records, under comp.r2.<window>.*: each model's MASE ratio to the benchmark per
target and horizon group, interval coverage where a model gives intervals, the round-two
combination (settings_r2.toml [combination]: C2 excluded), its live forecast and annual
growth, and provisional DM-HLN results of the registered round-two comparisons (the
hypothesis analyses are committed after the registration is merged, as the two-PR rule
requires). The backtests themselves are rerun by their own scripts, not here: they take
more than an hour, which the CI recompute cannot afford.
"""
from __future__ import annotations

import math
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

from datalayer import record
from forecasting.competition.backtest import _start
from forecasting.competition.data import full_data
from forecasting.competition.evaluate import (FIT_RTOL, GROUPS, attach_outcomes, combine, compare,
                                              group_loss)
from forecasting.competition.models import TARGETS
from forecasting.competition.report import INPUTS, QNA, SUM_ATOL, annual, intervals

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "forecasts" / "competition"
S2 = tomllib.loads((ROOT / "forecasting" / "competition" / "settings_r2.toml").read_text())
ALPHA = tomllib.loads((ROOT / "forecasting" / "competition" / "settings.toml").read_text())["test"]["alpha"]
R2_MEMBERS = list(S2["combination"]["members_from"])
CONTAM = {"C2": "; possibly contaminated (settings_r2.toml [contamination])"}
R1_SINGLE = ["B1", "B2", "B3", "C3", "D1", "D2", "D3", "E1"]


def _meta_sums(meta: Path) -> dict:
    m = tomllib.loads(meta.read_text())
    return {k.strip('"'): v for k, v in m["sum_log_forecast"].items()}


def inputs(window: str) -> tuple[pd.DataFrame, list[Path]]:
    files = [OUT / f"{window}.csv", OUT / f"r2_{window}.csv", OUT / "c1" / f"C1_{window}.csv",
             *sorted((OUT / "c2").glob(f"*_{window}.csv"))]
    frames, used = [], []
    for f in files:
        if not f.exists():
            continue
        d = pd.read_csv(f)
        sums = _meta_sums(f.with_suffix(".meta.toml"))
        for mdl, s in sums.items():
            got = float(d[d["model"] == mdl]["log_forecast"].sum())
            if not np.isclose(got, s, rtol=1e-10, atol=0):   # as hyptest.check_csv (review 41, F6)
                raise SystemExit(f"{f.name}: {mdl} check sum {got!r} != meta {s!r}")
        if "q10" not in d:
            d["q10"] = np.nan; d["q90"] = np.nan
        frames.append(d); used.append(f)
    return pd.concat(frames, ignore_index=True), used


def report_r2(window: str, produced_by: str) -> dict:
    full = full_data()
    bt, used = inputs(window)
    sc = attach_outcomes(bt, full, start_of=lambda T: _start(window, T))
    fin1 = combine(sc)                                       # round-one combination (FINAL)
    present = set(sc["model"])
    members = [m for m in R2_MEMBERS if m in present]
    fin2 = combine(sc, members=members)
    fin2["model"] = "R2FINAL"
    fin2 = intervals(fin2)
    allsc = pd.concat([sc, fin1.drop(columns=["members"]),
                       fin2.drop(columns=["members", "log_err", "lo80", "hi80"])], ignore_index=True)
    T = sc["origin"].max()
    pre = f"comp.r2.{window}."
    per = f"origins {sc['origin'].min()}-{T}"

    def rec(rid, val, transform, period, units, kind="model", rtol=FIT_RTOL, sid=INPUTS):
        record(pre + rid, float(val), series_id=sid, transform=transform, period=period,
               produced_by=produced_by, units=units, kind=kind, rtol=rtol if kind == "model" else None)

    for f in used:
        d = pd.read_csv(f)
        for mdl in sorted(d["model"].unique()):
            s = float(d[d["model"] == mdl]["log_forecast"].sum())
            rec(f"check.{f.stem}.{mdl}.sum_log_forecast", s, f"sum of log forecasts in {f.relative_to(ROOT)}",
                per, "log points", rtol=SUM_ATOL / abs(s))
    models = [m for m in sorted(present) if m != "BENCH"]
    rec("settings.models_scored", len(models), "competitors with forecasts in this window", per, "count", rtol=None)
    rec("settings.r2_members", len(members), "candidate members of the round-two combination", per, "count",
        rtol=None)
    ratios = {}
    for tgt in TARGETS:
        for g in GROUPS:
            b = float(group_loss(allsc, "BENCH", tgt, g).mean())
            for m in models + ["FINAL", "R2FINAL"]:
                v = float(group_loss(allsc, m, tgt, g).mean())
                if not math.isfinite(v):
                    continue
                ratios[(tgt, m, g)] = v / b
                rec(f"{tgt}.{m}.{g}.ratio", v / b, "mase relative to BENCH" + CONTAM.get(m[:2], ""), per, "ratio")
        # coverage of the 80 % intervals the models give themselves (F2, C1, C2) and of R2FINAL
        # rows with a zero-width interval (C2H before MIN_ERRORS known errors) carry no interval (review 42, F2)
        iv = sc[(sc["target"] == tgt) & sc["outcome"].notna() & sc["q10"].notna() & (sc["q90"] > sc["q10"])]
        for m, d in iv.groupby("model"):
            for g, steps in GROUPS.items():
                dd = d[d["step"].isin(steps)]
                if len(dd):
                    cov = ((dd["outcome"] >= np.exp(dd["q10"])) & (dd["outcome"] <= np.exp(dd["q90"]))).mean() * 100
                    rec(f"{tgt}.{m}.{g}.cov80", cov, "share of outcomes inside the model's 80 % interval"
                        + CONTAM.get(m[:2], ""), per, "%")
        f2 = fin2[(fin2["target"] == tgt) & fin2["outcome"].notna() & fin2["lo80"].notna()]
        for g, steps in GROUPS.items():
            ff = f2[f2["step"].isin(steps)]
            if len(ff):
                cov = ((ff["outcome"] >= ff["lo80"]) & (ff["outcome"] <= ff["hi80"])).mean() * 100
                rec(f"{tgt}.R2FINAL.{g}.cov80", cov, "share of outcomes inside the real-time 80 % interval", per, "%")
        if window == "expanding":
            col = TARGETS[tgt]
            lvl = np.exp(full.q[col].dropna())
            unit = "EUR million, reference-year 2015 prices" if "_VOL_" in tgt else "EUR million, current prices"
            live = fin2[(fin2["target"] == tgt) & (fin2["origin"] == T)].sort_values("step")
            for _, r in live.iterrows():
                for k in ("forecast", "lo80", "hi80"):
                    rec(f"{tgt}.R2FINAL.{r['period']}.{'point' if k == 'forecast' else k}", r[k],
                        "round-two real-time combination, level", str(r["period"]), unit)
                mem = r["members"].split("+")
                rec(f"{tgt}.R2FINAL.step{r['step']}.n_members", 0 if mem == ["BENCH"] else len(mem),
                    "models in the live round-two combination (0 = benchmark only)", str(r["period"]), "count",
                    rtol=None)
            for m in models + ["R2FINAL"]:
                d = allsc[(allsc["target"] == tgt) & (allsc["model"] == m) & (allsc["origin"] == T)]
                if d.empty:
                    continue
                path = pd.concat([lvl, pd.Series(d["forecast"].to_numpy(), index=pd.PeriodIndex(d["period"], freq="Q"))])
                for y, gr in annual(path).items():
                    if y >= T.year:
                        rec(f"{tgt}.{m}.{y}.growth_pct", gr,
                            "growth of the annual mean; the origin year mixes observed and forecast quarters",
                            str(y), "%", sid=[QNA[tgt], *INPUTS])
    # C2 clean origins: no candidate's model card states a training-data cut-off
    # (forecasts/competition/c2/cutoffs.toml), so under settings_r2.toml [contamination]
    # every origin counts as possibly contaminated and every C2 test is untestable
    cut = tomllib.loads((OUT / "c2" / "cutoffs.toml").read_text())
    for code, c in cut.items():
        n_clean = 0 if not c.get("cutoff") else int((sc["origin"].unique() > pd.Period(c["cutoff"], freq="Q")).sum())
        rec(f"c2.{code}.clean_origins", n_clean, "origins after the candidate's stated training-data cut-off", per,
            "count", rtol=None)
    # provisional registered tests (expanding window decides; C2 on clean origins: none, see [contamination])
    tests = {}
    if window == "expanding":
        r2 = S2["round2"]
        last = pd.Period(tomllib.loads((ROOT / "forecasting" / "competition" / "settings.toml").read_text())
                         ["backtest"]["last_origin"], freq="Q")
        scx = allsc[allsc["origin"] <= last]
        for chal in ["A3", "C1", *r2["new_models"], "R2FINAL"]:
            if chal not in set(scx["model"]):
                continue
            for inc in (["BENCH", "FINAL"] if chal == "R2FINAL" else r2["incumbents"]):
                if (chal, inc) == ("A3", "B1"):
                    continue
                for tgt in TARGETS:
                    for g in GROUPS:
                        r = compare(scx, chal, inc, tgt, g)
                        tests[(chal, inc, tgt, g)] = r
                        if math.isfinite(r["p_value"]):
                            rec(f"test.{chal}_vs_{inc}.{tgt}.{g}.p_value", r["p_value"],
                                f"provisional one-sided DM-HLN, {chal} vs {inc}", f"origins {r['first']}-{r['last']}",
                                "p-value")
        # round one's registered H2 pairs that need a round-two model (make_hypotheses.py
        # COMPARISONS); A3 vs B1 is round one's registration, so it is run here
        for chal, inc in (("A3", "A2"), ("C1", "A2"), ("A3", "B1"), ("A3", "D1"), ("A3", "D3"), ("D1", "A2")):
            if not {chal, inc} <= set(scx["model"]):
                continue
            for tgt in TARGETS:
                for g in GROUPS:
                    r = compare(scx, chal, inc, tgt, g)
                    tests[(chal, inc, tgt, g)] = r
                    if math.isfinite(r["p_value"]):
                        rec(f"test.{chal}_vs_{inc}.{tgt}.{g}.p_value", r["p_value"],
                            f"provisional one-sided DM-HLN, {chal} vs {inc} (round-one registration)",
                            f"origins {r['first']}-{r['last']}", "p-value")
        # Holm within each comparison's family of 12
        fams = {}
        for (c, i, t, g), r in tests.items():
            fams.setdefault((c, i), []).append(((t, g), r["p_value"]))
        nrej = 0
        for (c, i), lst in fams.items():
            ps = sorted([(p, k) for k, p in lst if math.isfinite(p)])
            m_ = len(lst)
            run = 0.0
            for j, (p, k) in enumerate(ps):
                adj = min(1.0, max(run, (m_ - j) * p)); run = adj
                rec(f"test.{c}_vs_{i}.{k[0]}.{k[1]}.holm", adj, "Holm-adjusted p within the comparison's 12 tests",
                    "provisional", "p-value")
                nrej += adj < ALPHA
        rec("summary.provisional_rejections", nrej, "registered round-two tests rejected at Holm 5 % (provisional)",
            per, "count", rtol=None)
    singles = [m for m in models if m not in ("FINAL",)]
    rec("summary.groups", len(TARGETS) * len(GROUPS), "targets x horizon groups", per, "count", rtol=None)
    for m in models + ["R2FINAL"]:
        n = sum(ratios.get((t, m, g), np.inf) < 1 for t in TARGETS for g in GROUPS)
        rec(f"summary.{m}.below_bench_groups", n, f"groups where {m}'s mase ratio to BENCH is below 1", per,
            "count", rtol=None)
    fin2.drop(columns=["log_err"]).to_csv(OUT / f"r2_{window}_final.csv", index=False, float_format="%.10g")
    return {"T": str(T), "ratios": ratios, "tests": tests, "singles": singles}
