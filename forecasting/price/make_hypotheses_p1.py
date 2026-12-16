#!/usr/bin/env python3
"""Write the P1 price round's hypothesis files H-1301..H-1324 from settings_p1.toml
(Tatu, 2026-12-16). Run once, before any result of the round.

    python forecasting/price/make_hypotheses_p1.py

The numbers start at H-1301, clear of the ranges used by rounds four to six on other
branches, so the files do not collide when those branches merge.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SETTINGS = ROOT / "forecasting" / "price" / "settings_p1.toml"
OUT = ROOT / "hypotheses"
FIRST = 1301
LABELS = {"FI_EXP_PRICE_SA": "export price deflator", "FI_IMP_PRICE_SA": "import price deflator"}
NAMES = {
    "PTECM": "PTECM (pass-through error-correction model)",
    "P1": "P1 (Freystätter's pricing equation, the restricted case of PTECM)",
    "B1-CPB-L2": "B1-CPB-L2 (the baseline Bayesian VAR)",
    "BENCH": "BENCH (the univariate benchmark ensemble)",
}
SERIES = sorted(["FI_QNA_EXP_Q", "FI_QNA_IMP_Q", "FI_QNA_DEMAND_Q", "WORLD_CPB_WTM_M",
                 "EA_EUROSTAT_EURUSD_Q", "FI_EUROSTAT_NAQ_GDP_Q", "FI_EUROSTAT_NAQ_EMP_Q",
                 "FI_BIS_EER_M"])


def main() -> None:
    s = tomllib.loads(SETTINGS.read_text())
    r, t = s["round"], s["test"]
    sha = hashlib.sha256(SETTINGS.read_bytes()).hexdigest()
    if any(OUT.glob("H-*-p1-*.md")):
        raise SystemExit("the P1 round is already registered")
    today = dt.date.today().isoformat()
    n = FIRST - 1
    o0, o1 = r["decision_origins"]
    for chal in r["challengers"]:
        for opp in r["opponents"]:
            for tgt in r["targets"]:
                for g, steps in r["groups"].items():
                    n += 1
                    hid = f"H-{n:04d}"
                    slug = f"p1-{chal.lower()}-vs-{opp.lower()}-{tgt.lower().replace('_', '-')}-{g}"
                    lab = LABELS[tgt]
                    body = f'''+++
id = "{hid}"
title = "P1 round {chal} vs {opp}: {lab}, {g} horizons"
registered = "{today}"
status = "registered"

statement = "{NAMES[chal]} has a lower mean scaled absolute forecast error than {NAMES[opp]} for Finland's {lab} ({tgt}), steps {steps[0]}-{steps[-1]} after the last published quarter, expanding-window backtest"
prediction = "no direction recorded before testing"
series = {SERIES!r}
sample = "decision origins {o0}-{o1} with every outcome of steps {steps[0]}-{steps[-1]} published; estimation from 2000Q1, expanding window; the 40-quarter rolling window and the holdout origins {r['holdout_origins'][0]}-{r['holdout_origins'][1]} are reported, not used in the decision; {opp} forecasts are the cached round-three outputs named in the settings"
transforms = "{tgt}: {r['target_definition']}; model inputs as forecasting/price/settings_p1.toml [data]; every parameter, mean and filter fitted inside each estimation window"
test = "{t['test']}; settings forecasting/price/settings_p1.toml sha256 {sha}"
decision_rule = "{t['decision_rule']}"
alpha = {t['alpha']}
family = "p1-price-round"

alternatives_considered = "a win can come from the opponent's cached forecasts having been produced with code of another branch (PR #34), from revisions in the single pinned vintage (not reproduced), or from luck across 24 tests (Holm guards the last)"
+++

# {hid}: P1 round {chal} vs {opp}, {lab}, {g} horizons

## Rationale

Contender #2 of the price top 10 (pass-through ECM) and Freystätter (2003) as its restricted
case, approved by Tatu on 2026-12-16 (settings file header). The BVAR baseline loses to the
univariate benchmark on prices; this round asks whether an error-correction model with
partial exchange-rate pass-through and a cost gap does better.

## Data needed

All series listed are pinned in `data/series.toml`. Opponent forecasts:
`forecasts/price/opponents/` (sha256 in the settings file).
'''
                    (OUT / f"{hid}-{slug}.md").write_text(body)
    print(f"wrote H-{FIRST:04d}..H-{n:04d}")


if __name__ == "__main__":
    main()
