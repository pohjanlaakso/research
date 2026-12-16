"""Round five: a prospective test of the three-variable add-on (V08 + V09 + V20) to the
BVAR baseline B1-CPB-L2 (forecasting/competition/settings_r5.toml, approved by Tatu
2026-12-16).

No backtest: every published quarter was used in round four. Each new data vintage gets
one forecast round per model from the last published quarter, appended to the
append-only log forecasts/competition/r5/log.csv before any of its target quarters is
published. Scoring (`scored`) uses only those logged forecasts, against first releases
from later pinned vintages.

    python forecasts/competition/r5_forecast.py [--force] [--dry-run]   # log a round
"""
from __future__ import annotations

import hashlib
import json
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

from forecasting import log as flog
from forecasting.competition import models as M
from forecasting.competition import round3 as R
from forecasting.competition import round4 as R4

ROOT = Path(__file__).resolve().parents[2]
SETTINGS = ROOT / "forecasting" / "competition" / "settings_r5.toml"
LOG = ROOT / "forecasts" / "competition" / "r5" / "log.csv"
PRODUCED_BY = "forecasts/competition/r5_forecast.py"
INCUMBENT, CHALLENGER = "B1-CPB-L2", "R5-ADDON"
ADDON = ("V08", "V09", "V20")
GROUPS = R4.GROUPS
QUANTILES = (0.025, 0.1, 0.5, 0.9, 0.975)

# The log names, per target, the published QNA series and selection whose last quarter is
# the origin. The price targets are implicit deflators (current-price value / volume, as
# settings_r3.toml [targets]); their origin is fixed by the volume selection, which is
# published in the same release.
QNA = {"FI_EXP_VOL_SA": ("FI_QNA_EXP_Q", "P6K"), "FI_EXP_PRICE_SA": ("FI_QNA_EXP_Q", "P6K"),
       "FI_IMP_VOL_SA": ("FI_QNA_IMP_Q", "P7R"), "FI_IMP_PRICE_SA": ("FI_QNA_IMP_Q", "P7R")}
VOLUME, VALUE = "kausitvv2015", "kausitcp"

# Every pinned series the two models read (frozen in the hypotheses of round five);
# r5_forecast.py fails if a run reads one not listed here.
SERIES = sorted(["BIS_EER_WEIGHTS_BROAD", "EA_EUROSTAT_EURUSD_M", "FI_BIS_EER_M",
                 "FI_NAIO_USE_BP_IMP_A", "FI_NAIO_USE_BP_TOTAL_A", "FI_PRICE_EXPIMP_M",
                 "FI_QNA_DEMAND_Q", "FI_QNA_EXP_Q", "FI_QNA_IMP_Q", "FI_TULLI_SITC1_HIST_M",
                 "FI_TULLI_SITC1_M", "FIN_UNIDO_IIP_SA_M", "WORLD_CPB_WTM_M",
                 *[f"{c}_UNIDO_IIP_SA_M" for c in ("CHN", "DEU", "GBR", "NLD", "NOR", "POL", "SWE", "USA")]])


def settings() -> dict:
    return tomllib.loads(SETTINGS.read_text())


def specs() -> dict[str, dict]:
    """The two registered models: B1-CPB-L2 and B1-CPB-L2 with V08, V09, V20 applied in order."""
    s = R4.start_spec()
    for tid in ADDON:
        s = R4.apply_change(s, {"id": tid})
        if s is None:
            raise RuntimeError(f"{tid} does not apply to B1-CPB-L2")
    return {INCUMBENT: R4.start_spec(), CHALLENGER: s}


def select_of(target: str) -> dict:
    return {"contentscode": VOLUME, "taloustoimi_1_20180101": QNA[target][1]}


def forecast(full, T: pd.Period, spec: dict, model: str) -> dict[str, dict]:
    """Posterior quantiles of each target's level, steps 1..13, the last observed level and
    the MASE scale at origin T (expanding window), as round four's origin_forecast."""
    s0 = pd.Period(spec["start"], freq="Q")
    names = spec["vars"]
    Z = R4.variables(full, T, s0, names)
    Z = M._contiguous_to_T(Z.dropna(), T, model)
    paths, info = R.bvar(Z, T, spec)
    g = {c: paths[:, :, names.index(c)] for c in ("x_vol", "m_vol", "x_p", "m_p")}
    from forecasting.models import mase_scale
    out = {}
    for tgt, col in R.TARGETS.items():
        lvl = np.exp(full.q[col].dropna().loc[:T])
        if lvl.index[-1] != T:
            raise RuntimeError(f"{tgt}: last observed quarter {lvl.index[-1]} is not the origin {T}")
        qs = np.exp(np.quantile(g[col], QUANTILES, axis=0))      # quantiles of exp = exp of quantiles
        out[tgt] = {"q": qs, "last": float(lvl.iloc[-1]), "scale": mase_scale(lvl),
                    "opt_success": bool(info.get("opt_success", True))}
    return out


def make_rows(full, T: pd.Period, run_id: str, created: str, commit: str, vint: str
              ) -> tuple[list[dict], dict[str, bool]]:
    """Log rows of both models at origin T, and per model whether its hyperparameter search
    converged (recorded in RUNS)."""
    rows, conv = [], {}
    for model, spec in specs().items():
        fc = forecast(full, T, spec, model)
        conv[model] = all(f["opt_success"] for f in fc.values())
        for tgt, f in fc.items():
            q = f["q"]
            for s in range(1, M.H + 1):
                rows.append({
                    "run_id": run_id, "created_utc": created, "commit": commit, "model": model,
                    "target": tgt, "target_series": QNA[tgt][0],
                    "target_select": json.dumps(select_of(tgt), sort_keys=True),
                    "origin_period": str(T), "target_period": str(T + s), "horizon": s,
                    **{k: f"{q[i, s - 1]:.6f}" for i, k in enumerate(("lo95", "lo80", "point", "hi80", "hi95"))},
                    "last": f"{f['last']:.6f}", "mase_scale": f"{f['scale']:.6f}",
                    "input_vintages": vint, "produced_by": PRODUCED_BY,
                })
    return rows, conv


RUNS = ROOT / "forecasts" / "competition" / "r5" / "runs.csv"


def record_run(run_id: str, origin: str, conv: dict[str, bool]) -> None:
    """Append one line per model to RUNS: did the marginal-likelihood search converge."""
    new = not RUNS.exists()
    with RUNS.open("a") as f:
        if new:
            f.write("run_id,origin_period,model,opt_success\n")
        for m, ok in conv.items():
            f.write(f"{run_id},{origin},{m},{str(ok).lower()}\n")


def run_id_of(day: str, vint: str) -> str:
    return day + "_" + hashlib.sha256(vint.encode()).hexdigest()[:8]


# ----------------------------------------------------------------------------- scoring
def scored_rounds(rows: list[dict]) -> pd.DataFrame:
    """The scored round per origin (settings_r5.toml [protocol] scored_round): the first run
    logged for that origin, made from the first pinned vintage that publishes it (the log
    is append-only and in time order). Later runs for the same origin are kept in the log
    but not scored."""
    d = pd.DataFrame(rows)
    if d.empty:
        return d
    first = d.groupby("origin_period")["run_id"].agg(lambda r: list(dict.fromkeys(r))[0])
    return d[d["run_id"] == d["origin_period"].map(first)].copy()


def truth(series: dict[str, list[tuple[str, pd.DataFrame]]], target: str) -> tuple[dict, dict]:
    """First and latest release of a target's level per quarter, from the pinned vintages
    of its QNA series in time order: series[sid] = [(vintage, frame), ...]."""
    from features.pipeline import select
    sid, item = QNA[target]
    first, latest = {}, {}
    for _, f in sorted(series[sid], key=lambda x: x[0]):
        vol = select(f, {"contentscode": VOLUME, "taloustoimi_1_20180101": item}).dropna()
        if target.endswith("_VOL_SA"):
            lv = vol
        else:
            val = select(f, {"contentscode": VALUE, "taloustoimi_1_20180101": item}).dropna()
            lv = (val / vol).dropna()
        for p, v in lv.items():
            first.setdefault(str(p), float(v))
            latest[str(p)] = float(v)
    return first, latest


def scored(rows: list[dict], series: dict) -> pd.DataFrame:
    """Scaled absolute errors of the scored rounds against first and latest release
    (NaN where the target quarter is not yet published)."""
    d = scored_rounds(rows)
    if d.empty:
        return d
    for c in ("point", "mase_scale", "horizon"):
        d[c] = d[c].astype(float)
    tr = {t: truth(series, t) for t in d["target"].unique()}
    d["actual_first"] = [tr[t][0].get(p, np.nan) for t, p in zip(d["target"], d["target_period"])]
    d["actual_latest"] = [tr[t][1].get(p, np.nan) for t, p in zip(d["target"], d["target_period"])]
    for k in ("first", "latest"):
        d[f"loss_{k}"] = (d[f"actual_{k}"] - d["point"]).abs() / d["mase_scale"]
    d["group"] = d["horizon"].astype(int).map({s: g for g, ss in GROUPS.items() for s in ss})
    return d


def ratios(sc: pd.DataFrame, truth_kind: str = "first") -> dict:
    """MASE ratio challenger / incumbent per (target, group) on the pairs both models have,
    with the number of pairs."""
    col = f"loss_{truth_kind}"
    d = sc[sc[col].notna()]
    k = ["target", "origin_period", "horizon"]
    d = d[d.groupby(k)["model"].transform("nunique") == 2]
    out = {}
    for (tgt, g), x in d.groupby(["target", "group"]):
        m = x.groupby("model")[col].mean()
        out[(tgt, g)] = {"ratio": float(m[CHALLENGER] / m[INCUMBENT]), "n": int(len(x) // 2)}
    return out


def accept(r: dict, aimed: list[str], groups: list[str], targets: list[str] | None = None,
           cap: float = 1.05) -> tuple[bool, dict]:
    """settings_r5.toml acceptance rule: geometric-mean ratio over the aimed targets below 1
    in every decision group, and no cell of those groups (every target, default the four of
    round three) above the cap. A missing cell fails the rule: it cannot be vetted."""
    targets = list(R.TARGETS) if targets is None else targets
    gm = {}
    for g in groups:
        v = [r[(t, g)]["ratio"] for t in aimed if (t, g) in r]
        gm[g] = float(np.exp(np.mean(np.log(v)))) if len(v) == len(aimed) else float("nan")
    need = [(t, g) for t in targets for g in groups]
    if any(k not in r for k in need):
        return False, gm
    ok = all(gm[g] < 1 for g in groups) and max(r[k]["ratio"] for k in need) <= cap
    return ok, gm


def read_log() -> list[dict]:
    return flog.read_rows(LOG)


def qna_vintages() -> dict[str, list[tuple[str, pd.DataFrame]]]:
    """Every vintage of the two QNA target series in data/raw/, oldest first, for `scored`."""
    import sys
    from datalayer import load_vintage
    sys.path.insert(0, str(ROOT / "scripts"))
    from score_forecasts import vintages_of
    return {sid: [(v, load_vintage(sid, v)) for v in vintages_of(sid)]
            for sid in ("FI_QNA_EXP_Q", "FI_QNA_IMP_Q")}
