"""Round six scoring (settings_r6.toml [scoring], stage 1): reads the committed backtest
files forecasts/competition/r6/parts/*.csv and records comp.r6.* results.

Point loss: |y - exp(median)| / MASE scale (as rounds three to five). Density loss: CRPS
of the level forecast from the 99 stored quantiles (CRPS = 2 x mean quantile score, the
quantiles of exp(log level) being exp of the log quantiles), divided by the same scale.
Coverage: share of outcomes inside the 10%-90% interval.
"""
from __future__ import annotations

import math
import sys
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

from forecasting.competition.evaluate import GROUPS, dm_one_sided
from forecasting.competition.round6 import QUANTS, TARGETS

ROOT = Path(__file__).resolve().parents[2]
PARTS = ROOT / "forecasts" / "competition" / "r6" / "parts"
S = tomllib.loads((ROOT / "forecasting" / "competition" / "settings.toml").read_text())
PCOLS = [f"p{int(round(q * 100)):02d}" for q in QUANTS]
FAMILIES = {   # registered stage-1 families (make_hypotheses_r6.py)
    "r6-mfosv-vs-b1-cpb-l2": ("MF-OSV", "loss", ["nowcast", "short", "medium"]),
    "r6-mfosv-crps-vs-b1-cpb-l2": ("MF-OSV", "crps", ["nowcast", "short", "medium"]),
    "r6-a1-vs-b1-cpb-l2": ("A1", "loss", ["nowcast", "short"]),
}
INC = "B1-CPB-L2"


def load(window: str, models: list[str] | None = None, check: bool = True) -> pd.DataFrame:
    """All parts of a window; with check, every part must carry the current code
    fingerprint (r6_backtest.fingerprint) and be complete, else ValueError."""
    fs = sorted(PARTS.glob(f"*_{window}_*.csv"))
    if check and fs:
        import importlib.util
        spec = importlib.util.spec_from_file_location("r6b", ROOT / "forecasts" / "competition" / "r6_backtest.py")
        r6b = importlib.util.module_from_spec(spec); spec.loader.exec_module(r6b)
        fp = r6b.fingerprint()
        bad = [f.name for f in fs if not r6b.part_ok(f.with_suffix(""), fp)]
        if bad:
            raise ValueError(f"{len(bad)} stale or incomplete round-six parts, e.g. {bad[:3]}")
    d = pd.concat([pd.read_csv(f) for f in fs], ignore_index=True) if fs else pd.DataFrame(columns=["origin"])
    if models is not None and len(d):
        d = d[d["model"].isin(models)]
    return d


def scored(bt: pd.DataFrame, full, window: str) -> pd.DataFrame:
    from forecasting.competition.backtest import _start
    from forecasting.models import mase_scale
    bt = bt.copy()
    if bt.empty:
        return pd.DataFrame(columns=["target", "origin", "step", "model", "loss", "crps", "covered"])
    bt["origin"] = pd.PeriodIndex(bt["origin"], freq="Q")
    bt["period"] = pd.PeriodIndex(bt["period"], freq="Q")
    out = []
    for tgt, col in TARGETS.items():
        lvl = np.exp(full.q[col].dropna())
        d = bt[bt["target"] == tgt].copy()
        if d.empty:
            continue
        d["outcome"] = d["period"].map(lambda p: lvl.get(p, np.nan))
        scales = {T: mase_scale(lvl.loc[_start(window, T):T]) for T in d["origin"].unique()}
        d["scale"] = d["origin"].map(scales)
        y = d["outcome"].to_numpy()
        d["loss"] = np.abs(y - np.exp(d["log_forecast"].to_numpy())) / d["scale"].to_numpy()
        Q = np.exp(d[PCOLS].to_numpy())
        ind = (y[:, None] < Q).astype(float)
        qs = (ind - QUANTS[None, :]) * (Q - y[:, None])
        d["crps"] = 2 * qs.mean(axis=1) / d["scale"].to_numpy()
        d["covered"] = ((np.exp(d["q10"]) <= y) & (y <= np.exp(d["q90"]))).astype(float)
        d.loc[np.isnan(y), ["loss", "crps", "covered"]] = np.nan
        out.append(d.drop(columns=PCOLS))
    return pd.concat(out, ignore_index=True)


def group_loss(sc: pd.DataFrame, model: str, tgt: str, group: str, col: str) -> pd.Series:
    steps = GROUPS[group]
    d = sc[(sc["model"] == model) & (sc["target"] == tgt) & (sc["step"].isin(steps))]
    w = d.pivot_table(index="origin", columns="step", values=col)
    return w.reindex(columns=steps).dropna().mean(axis=1)


def compare(sc, chal, inc, tgt, group, col="loss") -> dict:
    a, b = group_loss(sc, chal, tgt, group, col), group_loss(sc, inc, tgt, group, col)
    idx = a.index.intersection(b.index).sort_values()
    stat, p, n = dm_one_sided((a[idx] - b[idx]).to_numpy(), max(GROUPS[group]))
    return {"stat": stat, "p": p, "n": n, "ratio": float(a[idx].mean() / b[idx].mean()) if n else math.nan,
            "chal": float(a[idx].mean()) if n else math.nan, "inc": float(b[idx].mean()) if n else math.nan}


def coverage(sc, model, tgt, group) -> float:
    d = sc[(sc["model"] == model) & (sc["target"] == tgt) & sc["step"].isin(GROUPS[group])]
    return float(d["covered"].mean())


def stage1(sc: pd.DataFrame) -> dict:
    sys.path.insert(0, str(ROOT / "scripts"))
    from family_pvalues import holm
    alpha = S["test"]["alpha"]
    res = {}
    for fam, (chal, col, groups) in FAMILIES.items():
        cells = {}
        for tgt in TARGETS:
            for g in groups:
                cells[(tgt, g)] = compare(sc, chal, INC, tgt, g, col)
        size = len(TARGETS) * len(groups)
        ps = {f"{t}|{g}": (c["p"] if not math.isnan(c["p"]) else 1.0) for (t, g), c in cells.items()}
        adj = holm({**ps, **{f"missing{i}": 1.0 for i in range(size - len(ps))}})
        for (t, g), c in cells.items():
            c["p_holm"] = adj[f"{t}|{g}"]
            c["win"] = bool(c["p_holm"] < alpha)
        res[fam] = cells
    # outcome rule (settings_r6 [scoring] stage1_outcome), on the point-loss families
    for fam, chal in (("r6-mfosv-vs-b1-cpb-l2", "MF-OSV"), ("r6-a1-vs-b1-cpb-l2", "A1")):
        cells = res[fam]
        wins = sum(c["win"] for c in cells.values())
        rs = [c["ratio"] for c in cells.values()]
        worst = math.inf if any(math.isnan(r) for r in rs) else max(rs)   # a missing cell fails the rule
        res[f"{chal}.candidate"] = {"wins": wins, "worst": worst, "candidate": bool(wins >= 1 and worst <= 1.05)}
    return res


def ratio_rule(sc, chal, inc=INC) -> dict:
    """Round four's acceptance rule (aimed = all four targets), reported only."""
    r = {(t, g): compare(sc, chal, inc, t, g)["ratio"] for t in TARGETS for g in GROUPS}
    gm = {g: float(np.exp(np.mean([math.log(r[(t, g)]) for t in TARGETS]))) for g in GROUPS}
    wins = sum(v < 1 for v in gm.values())
    worst = math.inf if any(math.isnan(v) for v in r.values()) else max(r.values())
    return {"ratios": r, "geo_mean": gm, "groups_below_1": wins, "worst": worst,
            "accept": bool(wins >= 2 and worst <= 1.05)}
