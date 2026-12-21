"""Scores the P2 round (forecasting/price/settings_p2.toml) and records the results.

    python forecasting/price/score_p2.py

Reads the cached challenger forecasts (forecasts/price/challengers_p2/) and opponent
forecasts (forecasts/price/opponents/), checks every file's sha256 against the settings,
builds the challengers' implied price forecasts (log value - log volume), attaches the
published outcomes of the pinned QNA vintage, and records under price.p2.*:

- the 102 registered tests (H-1401..H-1502): one-sided DM-HLN p-value, Holm-adjusted p
  within each family (p2-price, p2-volume) and the decision, expanding window, decision origins;
- MASE ratios per challenger, opponent, target and group, expanding and rolling (reported);
- holdout ratios (reported) and the candidate flag of settings [test] candidate_rule.
"""
from __future__ import annotations

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")

import hashlib
import math
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "scripts", ROOT / "forecasting" / "price"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import datalayer  # noqa: E402
from forecasting.price.make_hypotheses_p2 import SETTINGS, settings, tests  # noqa: E402
from forecasting.price.score_p1 import dm_one_sided, mase_scale  # noqa: E402

PRODUCED_BY = "forecasting/price/score_p2.py"
CHAL = ROOT / "forecasts" / "price" / "challengers_p2"
OPP = ROOT / "forecasts" / "price" / "opponents"
RTOL = 1e-4      # Tatu 2026-12-14: model figures recompute to four decimals (relative)
SERIES = ["FI_QNA_EXP_Q", "FI_QNA_IMP_Q"]
SIDE = {"FI_EXP_PRICE_SA": "EXP", "FI_IMP_PRICE_SA": "IMP"}
COLS = ["origin", "target", "model", "step", "period", "log_forecast"]


def _sha_ok(path: Path, expected: str) -> None:
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    if sha != expected:
        raise ValueError(f"{path}: sha256 {sha} differs from the registered one")


def check_settings_frozen() -> None:
    sha = hashlib.sha256(SETTINGS.read_bytes()).hexdigest()
    for hid, *_ in tests():
        files = list((ROOT / "hypotheses").glob(f"{hid}-*.md"))
        m = re.search(r"settings_p2\.toml sha256 ([0-9a-f]{64})", files[0].read_text()) if len(files) == 1 else None
        if m is None or m.group(1) != sha:
            raise ValueError(f"{hid}: settings_p2.toml sha256 {sha} is not the registered one")


def _read(folder: Path, fname: str, shas: dict) -> pd.DataFrame:
    path = folder / fname
    _sha_ok(path, shas[fname])
    return pd.read_csv(path)


def implied_prices(d: pd.DataFrame) -> pd.DataFrame:
    """log price = log value - log volume, per model, origin and step (settings implied_price)."""
    out = []
    for tgt, side in SIDE.items():
        key = ["origin", "model", "step", "period"]
        val = d[d["target"] == f"FI_{side}_VAL_SA"].set_index(key)["log_forecast"]
        vol = d[d["target"] == f"FI_{side}_VOL_SA"].set_index(key)["log_forecast"]
        idx = val.index.intersection(vol.index)
        if len(idx) != len(val) or len(idx) != len(vol):
            raise ValueError(f"value and volume rows of {side} do not match one to one")
        p = (val[idx] - vol[idx]).rename("log_forecast").reset_index()
        p["target"] = tgt
        out.append(p)
    return pd.concat(out, ignore_index=True)


def forecasts(window: str) -> pd.DataFrame:
    s = settings()
    r = s["round"]
    shas = s["challenger_sources"]
    p1 = __import__("tomllib").loads((ROOT / "forecasting" / "price" / "settings_p1.toml").read_text())["opponents"]
    frames = []
    for m, f in r["challenger_files"].items():
        d = _read(CHAL, f.replace("<window>", window), shas)
        d = d[d["model"] == m]
        vols = d[d["target"].isin(r["volume_targets"])]
        frames.append(vols[COLS])
        if m != "BENCH":
            frames.append(implied_prices(d)[COLS])
    bench = _read(OPP, r["bench_price_file"].replace("<window>", window), p1)
    frames.append(bench[(bench["model"] == "BENCH") & bench["target"].isin(r["price_targets"])][COLS])
    base = _read(OPP, r["baseline_file"].replace("<window>", window), p1)
    frames.append(base[(base["model"] == r["baseline"])
                       & base["target"].isin(r["price_targets"] + r["volume_targets"])][COLS])
    bt = pd.concat(frames, ignore_index=True)
    bt["origin"] = pd.PeriodIndex(bt["origin"], freq="Q")
    bt["period"] = pd.PeriodIndex(bt["period"], freq="Q")
    a, b = r["origins"]
    return bt[(bt["origin"] >= pd.Period(a, freq="Q")) & (bt["origin"] <= pd.Period(b, freq="Q"))]


def levels() -> dict[str, pd.Series]:
    def qna(sid, item, code):
        d = datalayer.load(sid)
        d = d[(d["taloustoimi_1_20180101"] == item) & (d["contentscode"] == code)]
        return pd.Series(d["value"].to_numpy(float), index=pd.PeriodIndex(d["period"], freq="Q")).sort_index()

    xv, mv = qna("FI_QNA_EXP_Q", "P6K", "kausitvv2015"), qna("FI_QNA_IMP_Q", "P7R", "kausitvv2015")
    return {"FI_EXP_VOL_SA": xv, "FI_IMP_VOL_SA": mv,
            "FI_EXP_PRICE_SA": qna("FI_QNA_EXP_Q", "P6K", "kausitcp") / xv,
            "FI_IMP_PRICE_SA": qna("FI_QNA_IMP_Q", "P7R", "kausitcp") / mv}


def scored(window: str) -> pd.DataFrame:
    return score_frame(forecasts(window), levels(), window, int(settings()["round"]["rolling_quarters"]))


def score_frame(bt: pd.DataFrame, lv: dict[str, pd.Series], window: str, rq: int) -> pd.DataFrame:
    """Loss of each forecast row: |outcome - exp(log forecast)| over the origin's MASE scale
    (mean absolute quarterly change of the level up to the origin, from the first quarter
    (expanding) or the rolling window's first quarter)."""
    out = []
    for tgt, lvl in lv.items():
        lvl = lvl.dropna()
        d = bt[bt["target"] == tgt].copy()
        d["outcome"] = d["period"].map(lambda p: lvl.get(p, np.nan))
        first = (lambda T: None) if window == "expanding" else (lambda T: T - (rq - 1))
        scales = {T: mase_scale(lvl.loc[first(T):T]) for T in d["origin"].unique()}
        d["scale"] = d["origin"].map(scales)
        d["loss"] = (d["outcome"] - np.exp(d["log_forecast"])).abs() / d["scale"]
        out.append(d)
    return pd.concat(out, ignore_index=True)


def group_loss(sc, model, tgt, steps, origins) -> pd.Series:
    d = sc[(sc["model"] == model) & (sc["target"] == tgt) & sc["step"].isin(steps) & sc["origin"].isin(origins)]
    w = d.pivot_table(index="origin", columns="step", values="loss").reindex(columns=steps).dropna()
    return w.mean(axis=1)


def compare(sc, chal, opp, tgt, steps, origins) -> dict:
    a, b = group_loss(sc, chal, tgt, steps, origins), group_loss(sc, opp, tgt, steps, origins)
    idx = a.index.intersection(b.index).sort_values()
    stat, p, n = dm_one_sided((a[idx] - b[idx]).to_numpy(), max(steps))
    return {"stat": stat, "p": p, "n": n, "ratio": float(a[idx].mean() / b[idx].mean()) if len(idx) else math.nan}


def is_candidate(wins: int, worst_ratio: float, veto: float = 1.05) -> bool:
    """settings_p2 [test] candidate_rule: a price win against the baseline and no price
    ratio above the veto."""
    return wins >= 1 and worst_ratio <= veto


def results() -> dict:
    from family_pvalues import holm
    check_settings_frozen()
    s = settings()
    r, alpha = s["round"], float(s["test"]["alpha"])
    dec = pd.period_range(*r["decision_origins"], freq="Q")
    hold = pd.period_range(*r["holdout_origins"], freq="Q")
    pd_dec = "decision origins {}-{}".format(*r["decision_origins"])
    pd_hold = "holdout origins {}-{}".format(*r["holdout_origins"])
    sc = {w: scored(w) for w in r["windows"]}
    res, by_fam = {}, {}
    rows = tests()
    for hid, fam, c, o, t, g in rows:
        v = compare(sc["expanding"], c, o, t, r["groups"][g], dec)
        by_fam.setdefault(fam, {})[hid] = v
    adj = {}
    for fam, tv in by_fam.items():
        ps = {h: (1.0 if math.isnan(v["p"]) else v["p"]) for h, v in tv.items()}
        adj.update(holm(ps))
        for hid, v in tv.items():
            res[f"price.p2.{hid}.p_value"] = (v["p"], "one-sided DM-HLN p-value, expanding window, decision origins", "p-value", pd_dec)
            res[f"price.p2.{hid}.dm_stat"] = (v["stat"], "DM-HLN statistic (negative: challenger lower loss)", "statistic", pd_dec)
            res[f"price.p2.{hid}.n"] = (v["n"], "number of decision origins in the test", "count", pd_dec)
            res[f"price.p2.{hid}.p_holm"] = (adj[hid], f"Holm-adjusted p within the family {fam} ({len(ps)} tests; untestable counted as p = 1)", "p-value", pd_dec)
            res[f"price.p2.{hid}.beats"] = (int(adj[hid] < alpha), f"1 if Holm-adjusted p < {alpha}", "flag", pd_dec)
    for fam, tv in by_fam.items():
        res[f"price.p2.{fam}.tests"] = (len(tv), f"registered tests in the family {fam}", "count", pd_dec)
        res[f"price.p2.{fam}.wins"] = (sum(adj[h] < alpha for h in tv), f"tests in {fam} with Holm-adjusted p < {alpha}", "count", pd_dec)
        res[f"price.p2.{fam}.min_p_holm"] = (min(adj[h] for h in tv), f"smallest Holm-adjusted p in {fam}", "p-value", pd_dec)
    for w in r["windows"]:
        for hid, fam, c, o, t, g in rows:
            steps = r["groups"][g]
            v = compare(sc[w], c, o, t, steps, dec)
            res[f"price.p2.{w}.{c}_vs_{o}.{t}.{g}.ratio"] = (v["ratio"], f"MASE {c} / MASE {o}, decision origins, {w} window", "ratio", pd_dec)
            if w == "expanding":
                hv = compare(sc[w], c, o, t, steps, hold)
                if hv["n"]:
                    res[f"price.p2.holdout.{c}_vs_{o}.{t}.{g}.ratio"] = (hv["ratio"], f"MASE {c} / MASE {o}, holdout origins (reported)", "ratio", pd_hold)
                    res[f"price.p2.holdout.{c}_vs_{o}.{t}.{g}.n"] = (hv["n"], "holdout origins with every outcome of the group published", "count", pd_hold)
    # candidate rule (settings [test] candidate_rule), vs the baseline on prices
    for c in r["challengers"]:
        cells = [(hid, t, g) for hid, fam, cc, o, t, g in rows if fam == "p2-price" and cc == c and o == r["baseline"]]
        wins = sum(adj[h] < alpha for h, _, _ in cells)
        ratios = [res[f"price.p2.expanding.{c}_vs_{r['baseline']}.{t}.{g}.ratio"][0] for _, t, g in cells]
        if any(math.isnan(x) for x in ratios):
            raise ValueError(f"{c}: a price cell against the baseline has no common origins")
        worst = max(ratios)
        res[f"price.p2.{c}.price_wins_vs_baseline"] = (wins, "registered price cells won vs B1-CPB-L2 after Holm", "count", pd_dec)
        res[f"price.p2.{c}.price_worst_ratio_vs_baseline"] = (worst, "largest MASE ratio to B1-CPB-L2 over the 6 price cells, expanding", "ratio", pd_dec)
        res[f"price.p2.{c}.price_candidate"] = (int(is_candidate(wins, worst)), "1 if candidate under settings_p2 candidate_rule", "flag", pd_dec)
    return res


def main() -> None:
    from datalayer import record
    for rid, (val, transform, units, period) in results().items():
        if isinstance(val, float) and math.isnan(val):
            continue
        record(rid, float(val), series_id=SERIES, transform=transform, units=units,
               period=period, produced_by=PRODUCED_BY, kind="model",
               rtol=None if units in ("count", "flag") else RTOL)
    print("recorded")


if __name__ == "__main__":
    main()
