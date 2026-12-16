#!/usr/bin/env python3
"""Round six, stage 1 (settings_r6.toml [scoring]): scores the committed backtest files
(forecasts/competition/r6/parts/, written by r6_backtest.py), records comp.r6.* results
and writes forecasts/competition/r6/summary.md.

    python forecasts/competition/r6_score.py

Offline: reads only committed files and the pinned data.
"""
import json
import math
import os
import sys
from pathlib import Path

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ[_k] = _v

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from forecasting.competition import score_r6 as SC  # noqa: E402
from forecasting.competition.evaluate import GROUPS  # noqa: E402

PRODUCED_BY = "forecasts/competition/r6_score.py"
LABEL = {"FI_EXP_VOL_SA": "export volume", "FI_IMP_VOL_SA": "import volume",
         "FI_EXP_PRICE_SA": "export price", "FI_IMP_PRICE_SA": "import price"}
SERIES = ["BIS_EER_WEIGHTS_BROAD", "CHN_UNIDO_IIP_SA_M", "DEU_UNIDO_IIP_SA_M", "FIN_UNIDO_IIP_SA_M", "FI_BIS_EER_M",
          "FI_NAIO_USE_BP_IMP_A", "FI_NAIO_USE_BP_TOTAL_A", "FI_PRICE_EXPIMP_M", "FI_QNA_DEMAND_Q", "FI_QNA_EXP_Q",
          "FI_QNA_IMP_Q", "FI_TULLI_SITC1_HIST_M", "FI_TULLI_SITC1_M", "GBR_UNIDO_IIP_SA_M", "NLD_UNIDO_IIP_SA_M",
          "NOR_UNIDO_IIP_SA_M", "POL_UNIDO_IIP_SA_M", "SWE_UNIDO_IIP_SA_M", "USA_UNIDO_IIP_SA_M", "WORLD_CPB_WTM_M"]


def main() -> None:
    from datalayer import record
    from forecasting.competition.data import full_data
    full = full_data()
    sc = {w: SC.scored(SC.load(w), full, w) for w in ("expanding", "rolling")}
    first, last = str(sc["expanding"]["origin"].min()), str(sc["expanding"].dropna(subset=["loss"])["origin"].max())
    per = f"backtest origins {first}-{last}, expanding window"
    out = {}

    def rec(key, val, transform, units, period=per):
        if val is None or (isinstance(val, float) and not math.isfinite(val)):
            return
        rid = f"comp.r6.{key}"
        record(rid, float(val), series_id=SERIES, units=units, transform=transform, period=period,
               produced_by=PRODUCED_BY, kind="model", rtol=None)
        out[rid] = float(val)

    s1 = SC.stage1(sc["expanding"])
    lines = ["# Round six, stage 1 (backtest, provisional)", "",
             f"Origins {first}-{last}, expanding window. Ratio = challenger / B1-CPB-L2 "
             "(below 1 = challenger better). Holm-adjusted one-sided DM-HLN p-values.", ""]
    for fam, (chal, col, groups) in SC.FAMILIES.items():
        lines += [f"## {fam}", "", "| target | group | ratio | p (Holm) | n | win |", "|---|---|---|---|---|---|"]
        for (t, g), c in s1[fam].items():
            k = f"{fam}.{t}.{g}"
            rec(f"{k}.ratio", c["ratio"], f"{col} of {chal} / {col} of B1-CPB-L2, mean over origins and the group's steps", "ratio")
            rec(f"{k}.p_holm", c["p_holm"], "one-sided DM-HLN p-value, Holm-adjusted within the family", "p-value")
            rec(f"{k}.n", c["n"], "origins in the test", "origins")
            lines.append(f"| {LABEL[t]} | {g} | {c['ratio']:.3f} | {c['p_holm']:.3f} | {c['n']} | {'yes' if c['win'] else 'no'} |")
        lines.append("")
    for chal in ("MF-OSV", "A1"):
        c = s1[f"{chal}.candidate"]
        rec(f"{chal}.stage1.wins", c["wins"], "Holm-significant wins in the point-loss family", "count")
        rec(f"{chal}.stage1.worst", c["worst"], "largest MASE ratio over the family's cells", "ratio")
        rec(f"{chal}.stage1.candidate", int(c["candidate"]), "1 if at least one win and no ratio above 1.05", "flag")
        lines.append(f"- {chal}: {c['wins']} wins, worst ratio {c['worst']:.3f}, candidate: {'yes' if c['candidate'] else 'no'}")
    lines.append("")
    # reported comparisons (not decisive)
    lines += ["## Reported, not decisive", "", "| comparison | target | nowcast | short | medium |", "|---|---|---|---|---|"]
    pairs = [("Q-OSV", "B1-CPB-L2", "expanding"), ("MF-OSV", "Q-OSV", "expanding"),
             ("MF-OSV-late1", "B1-CPB-L2", "expanding"), ("MF-OSV-late2", "B1-CPB-L2", "expanding"),
             ("MF-OSV", "B1-CPB-L2", "rolling"), ("A1", "B1-CPB-L2", "rolling")]
    for chal, inc, w in pairs:
        for t in SC.TARGETS:
            rs = []
            for g in GROUPS:
                c = SC.compare(sc[w], chal, inc, t, g)
                rec(f"reported.{chal}_vs_{inc}.{w}.{t}.{g}.ratio", c["ratio"],
                    f"MASE of {chal} / MASE of {inc}", "ratio", period=per.replace("expanding", w))
                rs.append(f"{c['ratio']:.3f}" if math.isfinite(c["ratio"]) else "n/a")
            lines.append(f"| {chal} vs {inc} ({w}) | {LABEL[t]} | " + " | ".join(rs) + " |")
    lines += ["", "## 80% interval coverage (expanding)", "", "| model | target | nowcast | short | medium |", "|---|---|---|---|---|"]
    for m in ("B1-CPB-L2", "Q-OSV", "MF-OSV", "A1"):
        for t in SC.TARGETS:
            cv = [SC.coverage(sc["expanding"], m, t, g) for g in GROUPS]
            for g, v in zip(GROUPS, cv):
                rec(f"coverage.{m}.{t}.{g}", v, "share of outcomes inside the 10%-90% predictive interval", "share")
            lines.append(f"| {m} | {LABEL[t]} | " + " | ".join(f"{v:.2f}" for v in cv) + " |")
    # sampler diagnostics (settings_r6 [models.MF-OSV] diagnostics): smallest ESS over origins
    lines += ["", "## Sampler diagnostics (smallest effective sample size over origins, 1000 kept draws)", "",
              "| model | window | lambda | step-1 forecasts |", "|---|---|---|---|"]
    for m in ("MF-OSV", "Q-OSV", "MF-OSV-late1", "MF-OSV-late2"):
        for w in ("expanding", "rolling"):
            infos = [json.loads(f.read_text()) for f in sorted(SC.PARTS.glob(f"{m}_{w}_*.json"))]
            if not infos:
                continue
            le = min(i["lambda_ess"] for i in infos)
            fe = min(min(i["fc1_ess"].values()) for i in infos)
            rec(f"diag.{m}.{w}.lambda_ess_min", le, "smallest effective sample size of lambda over origins", "draws")
            rec(f"diag.{m}.{w}.fc1_ess_min", fe, "smallest effective sample size of a step-1 target forecast over origins", "draws")
            lines.append(f"| {m} | {w} | {le:.0f} | {fe:.0f} |")
    rr = SC.ratio_rule(sc["expanding"], "MF-OSV")
    rec("MF-OSV.ratio_rule.accept", int(rr["accept"]), "round-four acceptance rule, aimed = all four targets (reported)", "flag")
    lines += ["", f"Round-four ratio rule for MF-OSV (reported): geometric means "
              + ", ".join(f"{g} {v:.3f}" for g, v in rr["geo_mean"].items())
              + f"; worst cell {rr['worst']:.3f}; accept: {'yes' if rr['accept'] else 'no'}"]
    (ROOT / "forecasts" / "competition" / "r6" / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\nrecorded {len(out)} results")


if __name__ == "__main__":
    main()
