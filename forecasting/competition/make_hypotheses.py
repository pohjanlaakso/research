#!/usr/bin/env python3
"""Write the competition's hypothesis files from settings.toml (design v5).

    python forecasting/competition/make_hypotheses.py

One file per comparison x target x horizon group; the family is the comparison
(Tatu, 2026-12-11: one Holm family per question). Run once, at registration.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SETTINGS = ROOT / "forecasting" / "competition" / "settings.toml"
OUT = ROOT / "hypotheses"

TARGETS = {  # target -> (label, QNA series)
    "FI_EXP_VOL_SA": ("export volume", "FI_QNA_EXP_Q"),
    "FI_EXP_VAL_SA": ("export value", "FI_QNA_EXP_Q"),
    "FI_IMP_VOL_SA": ("import volume", "FI_QNA_IMP_Q"),
    "FI_IMP_VAL_SA": ("import value", "FI_QNA_IMP_Q"),
}
PARTNERS = [f"{c}_UNIDO_IIP_SA_M" for c in ("DEU", "SWE", "USA", "NLD", "CHN", "NOR", "POL", "GBR")]
PANEL = ["FI_TULLI_SITC1_HIST_M", "FI_TULLI_SITC1_M", "FI_PRICE_EXPIMP_M", "WORLD_CPB_WTM_M",
         "FIN_UNIDO_IIP_SA_M", *PARTNERS]
B1 = ["FI_QNA_EXP_Q", "FI_QNA_IMP_Q", *PARTNERS, "BIS_EER_WEIGHTS_BROAD", "FI_BIS_EER_M",
      "FIN_UNIDO_IIP_SA_M", "WORLD_CPB_WTM_M"]
ECM = [*B1, "FI_QNA_DEMAND_Q", "FI_NAIO_USE_BP_IMP_A", "FI_NAIO_USE_BP_TOTAL_A"]
SERIES = {"BENCH": [], "A1": PANEL, "A2": PANEL, "A3": PANEL, "C1": PANEL, "D1": PANEL,
          "D2": PANEL, "D3": PANEL, "B1": B1, "B1-t": B1, "B1-OSV": B1, "B1-growth": B1,
          "B1-cpb": B1, "E1": [], "B2": ECM, "B3": ECM, "C3": ECM}
ALL = sorted({s for v in SERIES.values() for s in v})
for k in ("STANDARD", "FRONTIER", "FINAL", "EQUAL", "SHRINK", "TRIMMED", "MEDIAN"):
    SERIES[k] = ALL
NAMES = {"BENCH": "the univariate benchmark ensemble", "STANDARD": "the standard-side equal-weight combination",
         "FRONTIER": "the frontier-side equal-weight combination", "FINAL": "the final combination",
         "EQUAL": "the equal-weight final combination", "SHRINK": "the shrink-to-equal combination",
         "TRIMMED": "the trimmed-mean combination", "MEDIAN": "the median combination"}
LIT_FRONTIER = {"nowcast": "challenger lower loss (literature: frontier strongest early)",
                "short": "no direction from the literature",
                "medium": "no gain expected (literature: standard models stronger one to three years out)"}

# (question, challenger, incumbent, prediction rule)
COMPARISONS = [
    ("H1 sides", "FRONTIER", "STANDARD", "lit"),
    ("H2 A3 vs A2", "A3", "A2", "lit"), ("H2 C1 vs A2", "C1", "A2", "lit"),
    ("H2 A3 vs B1", "A3", "B1", "lit"), ("H2 C3 vs B2", "C3", "B2", "lit"),
    ("H2 C3 vs B3", "C3", "B3", "lit"), ("H2 A3 vs D1", "A3", "D1", "lit"),
    ("H2 A3 vs D3", "A3", "D3", "lit"), ("H2 D1 vs A2", "D1", "A2", "none"),
    ("H3 standard vs benchmark", "STANDARD", "BENCH", "gain"),
    ("H3 frontier vs benchmark", "FRONTIER", "BENCH", "gain"),
    ("H4 final vs benchmark", "FINAL", "BENCH", "gain"),
    ("H5 shrink vs equal", "SHRINK", "EQUAL", "none"),
    ("H5b trimmed vs equal", "TRIMMED", "EQUAL", "none"),
    ("H5c median vs equal", "MEDIAN", "EQUAL", "none"),
    ("H6 B3 vs B2", "B3", "B2", "none"),
    ("H7 B1-t vs B1", "B1-t", "B1", "none"), ("H7b B1-OSV vs B1", "B1-OSV", "B1", "none"),
    ("H8 B1-growth vs B1", "B1-growth", "B1", "none"),
    ("H9 B1-cpb vs B1", "B1-cpb", "B1", "none"),
]


def name(m: str) -> str:
    return NAMES.get(m, m)


def main() -> None:
    s = tomllib.loads(SETTINGS.read_text())
    sha = hashlib.sha256(SETTINGS.read_bytes()).hexdigest()
    today = dt.date.today().isoformat()
    groups = s["groups"]
    n = max([int(p.name[2:6]) for p in OUT.glob("H-*.md")], default=0)
    for q, chal, inc, pred in COMPARISONS:
        fam = q.split(" ", 1)[0].lower() + "-" + q.split(" ", 1)[1].lower().replace(" ", "-")
        for tgt, (label, qna) in TARGETS.items():
            for g, steps in groups.items():
                n += 1
                hid = f"H-{n:04d}"
                slug = f"{fam}-{tgt.lower().replace('_', '-')}-{g}"
                series = sorted({qna, *SERIES[chal], *SERIES[inc]})
                if pred == "lit":
                    prediction = LIT_FRONTIER[g]
                elif pred == "gain":
                    prediction = "challenger lower loss"
                else:
                    prediction = "no direction recorded before testing"
                title = f"{q}: {label}, {g} horizons"
                body = f'''+++
id = "{hid}"
title = "{title}"
registered = "{today}"
status = "registered"

statement = "{name(chal)} has a lower mean scaled absolute forecast error than {name(inc)} for Finland's {label} ({tgt}), steps {steps[0]}-{steps[-1]} after the last published quarter, expanding-window backtest"
prediction = "{prediction}"
series = {series!r}
sample = "origins {s['backtest']['first_origin']}-{s['backtest']['last_origin']} with every outcome of steps {steps[0]}-{steps[-1]} published; estimation from {s['backtest']['estimation_start']} (or the first quarter all series exist), expanding window; the {s['backtest']['rolling_quarters']}-quarter rolling window is reported as robustness, not used in the decision"
transforms = "log levels of {tgt} as built by features/specs.toml; model inputs as in forecasting/competition/settings.toml; every transform fitted inside each estimation window (design v5 section 8.4)"
test = "one-sided Diebold-Mariano with HLN correction on mean scaled absolute errors over the group's steps, settings in forecasting/competition/settings.toml sha256 {sha}"
decision_rule = "{s['test']['decision_rule']}"
alpha = {s['test']['alpha']}
family = "{fam}"

alternatives_considered = "a win can come from the window (checked by the rolling-window result) or from revisions in the single pinned vintage, which favour no model by design but are not reproduced"
+++

# {hid}: {title}

## Rationale

Design v5 (`docs/design/trade-models-v2.md`, merged in PR 25) and its literature review
(`notes/2026-12-10-trade-model-literature-review.md`). Challenger: {name(chal)}.
Incumbent: {name(inc)}. Family `{fam}`: this comparison for the four targets and the
three horizon groups, Holm-adjusted together.

## Data needed

All series listed are pinned in `data/series.toml`. C2 candidates are registered
separately.
'''
                (OUT / f"{hid}-{slug}.md").write_text(body)
    print(n, "hypotheses up to", f"H-{n:04d}")


if __name__ == "__main__":
    main()
