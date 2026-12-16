#!/usr/bin/env python3
"""Write round six's hypothesis files (settings_r6.toml, approved by Tatu 2026-12-16).

    python forecasting/competition/make_hypotheses_r6.py

Families (one Holm family each):
  stage 1, backtest  r6-mfosv-vs-b1-cpb-l2        MASE, 4 targets x 3 groups
                     r6-mfosv-crps-vs-b1-cpb-l2   CRPS, 4 targets x 3 groups
                     r6-a1-vs-b1-cpb-l2           MASE, 4 targets x nowcast, short
  stage 2, new quarters
                     r6p-mfosv-vs-b1-cpb-l2       MASE, 4 targets x nowcast, short
                     r6p-a1-vs-b1-cpb-l2          MASE, 4 targets x nowcast, short
Run once, before any model of the round is run.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
COMP = ROOT / "forecasting" / "competition"
FILES = [COMP / "settings.toml", COMP / "settings_r4.toml", COMP / "settings_r5.toml", COMP / "settings_r6.toml"]
OUT = ROOT / "hypotheses"

from make_hypotheses_r3 import B1_SERIES, TARGETS  # noqa: E402  (same directory)

NAMES = {
    "MF-OSV": "MF-OSV (mixed-frequency BVAR with outlier-augmented stochastic volatility)",
    "A1": "A1 (equal-weight pool of bridge equations)",
}
SERIES = {
    "MF-OSV": ["FI_PRICE_EXPIMP_M", "WORLD_CPB_WTM_M"],
    "A1": ["FI_PRICE_EXPIMP_M", "WORLD_CPB_WTM_M", "FI_TULLI_SITC1_M", "FI_TULLI_SITC1_HIST_M"],
}
FAMILIES = [  # (family, challenger, metric, groups, stage)
    ("r6-mfosv-vs-b1-cpb-l2", "MF-OSV", "MASE", ["nowcast", "short", "medium"], 1),
    ("r6-mfosv-crps-vs-b1-cpb-l2", "MF-OSV", "CRPS", ["nowcast", "short", "medium"], 1),
    ("r6-a1-vs-b1-cpb-l2", "A1", "MASE", ["nowcast", "short"], 1),
    ("r6p-mfosv-vs-b1-cpb-l2", "MF-OSV", "MASE", ["nowcast", "short"], 2),
    ("r6p-a1-vs-b1-cpb-l2", "A1", "MASE", ["nowcast", "short"], 2),
]


def main() -> None:
    s = tomllib.loads(FILES[0].read_text())
    s6 = tomllib.loads(FILES[-1].read_text())
    shas = ", ".join(f"{f.relative_to(ROOT)} sha256 {hashlib.sha256(f.read_bytes()).hexdigest()}"
                     for f in FILES)
    today = dt.date.today().isoformat()
    n = max(int(p.name[2:6]) for p in OUT.glob("H-*.md"))
    for fam, ch, metric, groups, stage in FAMILIES:
        if any(OUT.glob(f"H-*-{fam}-*.md")):
            raise SystemExit(f"{fam} is already registered")
        for tgt, (lab, qna) in TARGETS.items():
            for g in groups:
                steps = s["groups"][g]
                n += 1
                hid = f"H-{n:04d}"
                slug = f"{fam}-{tgt.lower().replace('_', '-')}-{g}"
                ser = sorted({qna, *B1_SERIES, "WORLD_CPB_WTM_M", *SERIES[ch]})
                loss = ("mean scaled absolute forecast error" if metric == "MASE" else
                        "mean continuous ranked probability score (scaled by the MASE scale)")
                when = ("in the expanding-window backtest" if stage == 1 else
                        "in forecasts logged before their target quarters were published")
                tag = "backtest" if stage == 1 else "prospective"
                title = f"R6 {ch} vs B1-CPB-L2 ({metric}): {lab}, {g} horizons, {tag}"
                if stage == 1:
                    sample = (f"origins {s['backtest']['first_origin']}-{s['backtest']['last_origin']} "
                              f"with the outcome of steps {steps[0]}-{steps[-1]} published in the pinned vintage; "
                              "expanding window; the 40-quarter rolling window is reported as robustness; "
                              "provisional evidence (settings_r6.toml [scoring] stage1, stage1_bias)")
                    rule = (f"{s['test']['decision_rule']}; provisional: the outcome rule of settings_r6.toml "
                            "[scoring] stage1_outcome makes the challenger a candidate only")
                else:
                    sample = ("prospective only: the scored round per origin of forecasts/competition/r6/log.csv "
                              "(as settings_r5.toml [protocol] scored_round), origins from 2026Q3, "
                              f"steps {steps[0]}-{steps[-1]}, target quarters first released after registration, "
                              "up to the decision point (the first release of 2028Q3)")
                    rule = (f"{s['test']['decision_rule']}; the challenger is adopted only by the acceptance "
                            "rule of settings_r6.toml [scoring] stage2, not by this test")
                body = f'''+++
id = "{hid}"
title = "{title}"
registered = "{today}"
status = "registered"

statement = "{NAMES[ch]} has a lower {loss} than B1-CPB-L2 for Finland's {lab} ({tgt}), steps {steps[0]}-{steps[-1]} after the last published quarter, {when}"
prediction = "lower loss expected for the challenger; no target singled out (aimed at all four targets)"
series = {ser!r}
sample = "{sample}"
transforms = "{tgt}: as settings_r3.toml [targets]; model inputs as settings_r6.toml [models.{ch}]; every transform and hyperparameter fitted or sampled inside each origin's estimation window"
test = "one-sided Diebold-Mariano with HLN correction on the {metric} loss over the group's steps; settings {shas}"
decision_rule = "{rule}"
alpha = {s['test']['alpha']}
family = "{fam}"

alternatives_considered = "a win can come from the monthly data's ragged edge (only the price indices reach the new quarter at the cut-off), from the outlier-robust volatility after the pandemic, or from the shorter estimation sample; B1-CPB-L2 was chosen on the backtest origins, so stage 1 favours it; with few new quarters stage 2 has little power"
+++

# {hid}: {title}

## Rationale

Round six (`forecasting/competition/settings_r6.toml`), approved by Tatu on 2026-12-16
(decisions D1-D11 of `docs/design/round6-mf-bvar-bridge-proposal.md`). {NAMES[ch]}
against the baseline B1-CPB-L2 on the four volume and price targets. Family `{fam}`
({metric}, stage {stage}): Holm-adjusted together.

## Data needed

All series listed are pinned in `data/series.toml`.{" Scoring needs later vintages of `FI_QNA_EXP_Q` and `FI_QNA_IMP_Q`, promoted as they are released." if stage == 2 else ""}
'''
                (OUT / f"{hid}-{slug}.md").write_text(body)
    print("hypotheses up to", f"H-{n:04d}")


if __name__ == "__main__":
    main()
