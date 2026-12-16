#!/usr/bin/env python3
"""Write round five's hypothesis files (settings_r5.toml, Tatu 2026-12-16): R5-ADDON
(B1-CPB-L2 + V08, V09, V20) against B1-CPB-L2, four targets x three horizon groups, one
Holm family, scored prospectively on quarters released after registration.

    python forecasting/competition/make_hypotheses_r5.py

Run once, before any logged forecast of round five can be scored.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
SETTINGS = ROOT / "forecasting" / "competition" / "settings.toml"
SETTINGS_R4 = ROOT / "forecasting" / "competition" / "settings_r4.toml"
SETTINGS_R5 = ROOT / "forecasting" / "competition" / "settings_r5.toml"
OUT = ROOT / "hypotheses"
FAMILY = "r5-addon-vs-b1-cpb-l2"

from forecasting.competition.make_hypotheses_r3 import TARGETS  # noqa: E402
from forecasting.competition.round5 import SERIES  # noqa: E402


def main() -> None:
    s = tomllib.loads(SETTINGS.read_text())
    p5 = tomllib.loads(SETTINGS_R5.read_text())["protocol"]
    if any(OUT.glob(f"H-*-{FAMILY}-*.md")):
        raise SystemExit("round five is already registered")
    shas = ", ".join(f"{f.relative_to(ROOT)} sha256 {hashlib.sha256(f.read_bytes()).hexdigest()}"
                     for f in (SETTINGS, SETTINGS_R4, SETTINGS_R5))
    today = dt.date.today().isoformat()
    n = max(int(p.name[2:6]) for p in OUT.glob("H-*.md"))
    for tgt, (lab, _) in TARGETS.items():
        aimed = tgt in p5["aimed"]
        for g, steps in s["groups"].items():
            n += 1
            hid = f"H-{n:04d}"
            decided = g in p5["decision_groups"]
            title = f"R5 add-on (B1-CPB-L2 + price indices + euro-area demand split) vs B1-CPB-L2: {lab}, {g} horizons, prospective"
            body = f'''+++
id = "{hid}"
title = "{title}"
registered = "{today}"
status = "registered"

statement = "R5-ADDON (B1-CPB-L2 plus the export and import price indices and foreign demand split into the euro area and the rest of the world: round-four changes V08, V09, V20) has a lower mean scaled absolute forecast error than B1-CPB-L2 for Finland's {lab} ({tgt}), steps {steps[0]}-{steps[-1]} after the last published quarter, in forecasts logged before their target quarters were published"
prediction = "{'aimed at this target: lower error expected' if aimed else 'not aimed at: no direction recorded'}; {'decided on' if decided else 'reported only, not decided on'} at the decision point (settings_r5.toml [protocol])"
series = {SERIES!r}
sample = "prospective only: the scored round per origin of forecasts/competition/r5/log.csv (settings_r5.toml [protocol] scored_round), origins from 2026Q3, steps {steps[0]}-{steps[-1]}, target quarters first released after registration, up to the decision point ({p5['decision_point'].split(';')[0]}); no quarter published before registration is scored"
transforms = "{tgt}: as settings_r3.toml [targets]; model inputs as settings_r5.toml; every transform fitted inside each origin's expanding estimation window; truth = first release, latest release reported"
test = "one-sided Diebold-Mariano with HLN correction on mean scaled absolute errors over the group's steps; settings {shas}"
decision_rule = "{s['test']['decision_rule']}; R5-ADDON replaces B1-CPB-L2 only by the acceptance rule of settings_r5.toml [protocol], not by this test"
alpha = {s['test']['alpha']}
family = "{FAMILY}"

alternatives_considered = "with few new quarters the test has little power; a win or loss can come from one large surprise (for example a commodity price shock moving the deflators) or from revisions between first and latest release, which are reported side by side"
+++

# {hid}: {title}

## Rationale

Round five (`forecasting/competition/settings_r5.toml`). Round four's final 19-variable
BVAR overfit: on the holdout it beat B1-CPB-L2 only on export volumes. Tatu chose on
2026-12-16 to keep B1-CPB-L2 as the baseline and to test a small add-on chosen by economic
prior: the monthly export and import price indices (early readings of the two deflator
targets) and foreign demand split into the euro area and the rest of the world. Every
published quarter was already used in round four, so the add-on is scored only on
forecasts logged before their target quarters are published. Family `{FAMILY}`: four
targets and three horizon groups, Holm-adjusted together.

## Data needed

All series listed are pinned in `data/series.toml`. Scoring needs later vintages of
`FI_QNA_EXP_Q` and `FI_QNA_IMP_Q`, promoted to `data/raw/` as they are released.
'''
            (OUT / f"{hid}-{FAMILY}-{tgt.lower().replace('_', '-')}-{g}.md").write_text(body)
    print("hypotheses up to", f"H-{n:04d}")


if __name__ == "__main__":
    main()
