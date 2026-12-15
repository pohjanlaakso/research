#!/usr/bin/env python3
"""Write round three's hypothesis files from settings_r3.toml (approved by Tatu, 2026-12-15).

    python forecasting/competition/make_hypotheses_r3.py

Each B1 variant against B1 for the four round-three targets (export and import volume,
export and import price) and the three horizon groups, one Holm family per comparison;
plus B1 against the benchmark on the two price targets. Run once, at registration,
before any round-three result.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SETTINGS = ROOT / "forecasting" / "competition" / "settings.toml"
SETTINGS_R3 = ROOT / "forecasting" / "competition" / "settings_r3.toml"
OUT = ROOT / "hypotheses"

from make_hypotheses import B1, ECM  # noqa: E402  (same directory)

TARGETS = {
    "FI_EXP_VOL_SA": ("export volume", "FI_QNA_EXP_Q"),
    "FI_IMP_VOL_SA": ("import volume", "FI_QNA_IMP_Q"),
    "FI_EXP_PRICE_SA": ("export price", "FI_QNA_EXP_Q"),
    "FI_IMP_PRICE_SA": ("import price", "FI_QNA_IMP_Q"),
}
B1_SERIES = sorted(set(ECM))      # B1 has carried the import drivers since the 2026-12-11 amendment
EXTRA = {"B1-CPB": [], "B1-EXT": ["EA_EUROSTAT_EURUSD_M"], "B1-ALL": ["EA_EUROSTAT_EURUSD_M"]}
NAMES = {
    "B1": "B1 (Bayesian VAR)",
    "BENCH": "the univariate benchmark ensemble",
    "B1-PLR": "B1-PLR (B1 with the prior for the long run)",
    "B1-PLR-D": "B1-PLR-D (prior for the long run with drifting long-run relations)",
    "B1-TOT": "B1-TOT (B1 with terms of trade in place of the import price)",
    "B1-CPB": "B1-CPB (B1 with BIS-weighted CPB regional import volumes as foreign demand)",
    "B1-EXT": "B1-EXT (B1 with the ECB trade-equation price and cost variables)",
    "B1-ALL": "B1-ALL (terms of trade, CPB foreign demand, ECB variables and the prior for the long run together)",
    "B1-L2": "B1-L2 (B1 with 2 lags)",
    "B1-RE": "B1-RE (B1 conditioned on the ragged edge)",
}
PRED = {
    "B1-PLR": "challenger lower loss, largest at medium horizons (the paper's forecasting gains)",
    "B1-PLR-D": "challenger lower loss for exports at medium horizons if the market share drifts",
    "B1-RE": "challenger lower loss at the nowcast horizons, none later",
}


def main() -> None:
    s = tomllib.loads(SETTINGS.read_text())
    s3 = tomllib.loads(SETTINGS_R3.read_text())
    sha = hashlib.sha256(SETTINGS.read_bytes()).hexdigest()
    sha3 = hashlib.sha256(SETTINGS_R3.read_bytes()).hexdigest()
    today = dt.date.today().isoformat()
    r3 = s3["round3"]
    n = max(int(p.name[2:6]) for p in OUT.glob("H-*.md"))
    if "--after-data" in sys.argv:
        # second step: B1-EXT and B1-ALL, once EA_EUROSTAT_EURUSD_M is pinned
        reg = tomllib.loads((ROOT / "data" / "series.toml").read_text())["series"]
        if not reg.get("EA_EUROSTAT_EURUSD_M", {}).get("vintage"):
            raise SystemExit("EA_EUROSTAT_EURUSD_M has no pinned vintage: B1-EXT/B1-ALL cannot be registered yet")
        comps = [(v, "B1", r3["targets"]) for v in r3["variants_after_data"]]
        if any(p.name.startswith(f"H-{n:04d}-r3-b1-ext") or "r3-b1-ext" in p.name for p in OUT.glob("H-*.md")):
            raise SystemExit("B1-EXT is already registered")
    else:
        comps = [(v, "B1", r3["targets"]) for v in r3["variants"]]
        comps += [(a, b, t) for a, b, t in r3["also"]]
        if n != 612:
            raise SystemExit(f"expected round two's H-0612 as the last hypothesis, found H-{n:04d}")
    for chal, inc, tgts in comps:
        fam = f"r3-{chal.lower()}-vs-{inc.lower()}"
        for tgt in tgts:
            lab, qna = TARGETS[tgt]
            for g, steps in s["groups"].items():
                n += 1
                hid = f"H-{n:04d}"
                slug = f"{fam}-{tgt.lower().replace('_', '-')}-{g}"
                ser = sorted({qna, *B1_SERIES, *EXTRA.get(chal, [])}) if chal != "B1" or inc != "BENCH" \
                    else sorted({qna, *B1_SERIES})
                pred = PRED.get(chal, "no direction recorded before testing")
                title = f"R3 {NAMES[chal]} vs {inc}: {lab}, {g} horizons"
                body = f'''+++
id = "{hid}"
title = "{title}"
registered = "{today}"
status = "registered"

statement = "{NAMES[chal]} has a lower mean scaled absolute forecast error than {NAMES[inc]} for Finland's {lab} ({tgt}), steps {steps[0]}-{steps[-1]} after the last published quarter, expanding-window backtest"
prediction = "{pred}"
series = {ser!r}
sample = "origins {s['backtest']['first_origin']}-{s['backtest']['last_origin']} with every outcome of steps {steps[0]}-{steps[-1]} published; estimation as set for each model in forecasting/competition/settings_r3.toml, expanding window; the {s['backtest']['rolling_quarters']}-quarter rolling window is reported as robustness, not used in the decision"
transforms = "{tgt}: {s3['targets'][tgt]['definition'] if tgt in s3['targets'] else 'log level as in round one'}; model inputs as in forecasting/competition/settings_r3.toml; every transform fitted inside each estimation window"
test = "one-sided Diebold-Mariano with HLN correction on mean scaled absolute errors over the group's steps, settings in forecasting/competition/settings.toml sha256 {sha} and forecasting/competition/settings_r3.toml sha256 {sha3}"
decision_rule = "{s['test']['decision_rule']}"
alpha = {s['test']['alpha']}
family = "{fam}"

alternatives_considered = "a win can come from the window (checked by the rolling-window result), from revisions in the single pinned vintage, or, for variants estimated from 2000Q1, from the shorter sample alone"
+++

# {hid}: {title}

## Rationale

Round three (`forecasting/competition/settings_r3.toml`), approved by Tatu on 2026-12-15:
improve B1 before other models. Challenger: {NAMES[chal]}. Incumbent: {NAMES[inc]}.
Family `{fam}`: this comparison for the round's targets and the three horizon groups,
Holm-adjusted together.

## Data needed

All series listed are pinned in `data/series.toml`.
'''
                (OUT / f"{hid}-{slug}.md").write_text(body)
    print(n, "hypotheses up to", f"H-{n:04d}")


if __name__ == "__main__":
    main()
