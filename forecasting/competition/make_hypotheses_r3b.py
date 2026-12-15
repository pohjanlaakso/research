#!/usr/bin/env python3
"""Write round three step b's hypothesis files from settings_r3b.toml (Tatu, 2026-12-15).

    python forecasting/competition/make_hypotheses_r3b.py [--after-data]

Each variant against the new incumbent B1-CPB for the four round-three targets and the
three horizon groups, one Holm family per comparison. Run once per step, before any result
of the variants it registers.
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
SETTINGS_R3B = ROOT / "forecasting" / "competition" / "settings_r3b.toml"
OUT = ROOT / "hypotheses"

from make_hypotheses_r3 import B1_SERIES, TARGETS  # noqa: E402  (same directory)

NAMES = {
    "B1-CPB": "B1-CPB (B1 with BIS-weighted CPB regional import volumes as foreign demand)",
    "B1-CPB-L2": "B1-CPB-L2 (B1-CPB with 2 lags)",
    "B1-CPB-EXT": "B1-CPB-EXT (B1-CPB with the ECB trade-equation price and cost variables)",
}
EXTRA = {"B1-CPB-EXT": ["EA_EUROSTAT_EURUSD_M"]}
PRED = {"B1-CPB-L2": "challenger lower loss on the price targets (B1-L2's round-three pattern)"}


def main() -> None:
    s = tomllib.loads(SETTINGS.read_text())
    s3 = tomllib.loads(SETTINGS_R3.read_text())
    r = tomllib.loads(SETTINGS_R3B.read_text())["round3b"]
    sha = hashlib.sha256(SETTINGS.read_bytes()).hexdigest()
    sha3 = hashlib.sha256(SETTINGS_R3.read_bytes()).hexdigest()
    sha3b = hashlib.sha256(SETTINGS_R3B.read_bytes()).hexdigest()
    today = dt.date.today().isoformat()
    inc = r["incumbent"]
    if "--after-data" in sys.argv:
        reg = tomllib.loads((ROOT / "data" / "series.toml").read_text())["series"]
        if not reg.get("EA_EUROSTAT_EURUSD_M", {}).get("vintage"):
            raise SystemExit("EA_EUROSTAT_EURUSD_M has no pinned vintage: not registering yet")
        chals = r["variants_after_data"]
    else:
        chals = r["variants"]
    for c in chals:
        if any(OUT.glob(f"H-*-r3b-{c.lower()}-vs-*.md")):
            raise SystemExit(f"{c} is already registered")
    n = max(int(p.name[2:6]) for p in OUT.glob("H-*.md"))
    for chal in chals:
        fam = f"r3b-{chal.lower()}-vs-{inc.lower()}"
        for tgt in r["targets"]:
            lab, qna = TARGETS[tgt]
            for g, steps in s["groups"].items():
                n += 1
                hid = f"H-{n:04d}"
                slug = f"{fam}-{tgt.lower().replace('_', '-')}-{g}"
                ser = sorted({qna, *B1_SERIES, *EXTRA.get(chal, [])})
                title = f"R3b {NAMES[chal]} vs {inc}: {lab}, {g} horizons"
                tdef = s3["targets"][tgt]["definition"] if tgt in s3["targets"] else "log level as in round one"
                body = f'''+++
id = "{hid}"
title = "{title}"
registered = "{today}"
status = "registered"

statement = "{NAMES[chal]} has a lower mean scaled absolute forecast error than {NAMES[inc]} for Finland's {lab} ({tgt}), steps {steps[0]}-{steps[-1]} after the last published quarter, expanding-window backtest"
prediction = "{PRED.get(chal, 'no direction recorded before testing')}"
series = {ser!r}
sample = "origins {s['backtest']['first_origin']}-{s['backtest']['last_origin']} with every outcome of steps {steps[0]}-{steps[-1]} published; estimation as set for each model in forecasting/competition/settings_r3.toml and settings_r3b.toml, expanding window; the {s['backtest']['rolling_quarters']}-quarter rolling window is reported as robustness, not used in the decision"
transforms = "{tgt}: {tdef}; model inputs as in forecasting/competition/settings_r3.toml and settings_r3b.toml; every transform fitted inside each estimation window"
test = "one-sided Diebold-Mariano with HLN correction on mean scaled absolute errors over the group's steps, settings in forecasting/competition/settings.toml sha256 {sha}, forecasting/competition/settings_r3.toml sha256 {sha3} and forecasting/competition/settings_r3b.toml sha256 {sha3b}"
decision_rule = "{s['test']['decision_rule']}"
alpha = {s['test']['alpha']}
family = "{fam}"

alternatives_considered = "a win can come from the window (checked by the rolling-window result) or from revisions in the single pinned vintage"
+++

# {hid}: {title}

## Rationale

Round three, step b (`forecasting/competition/settings_r3b.toml`): Tatu made B1-CPB the
baseline for further tuning on 2026-12-15 and asked for two lags on top. Challenger:
{NAMES[chal]}. Incumbent: {NAMES[inc]}. Family `{fam}`: this comparison for the round's
targets and the three horizon groups, Holm-adjusted together.

## Data needed

All series listed are pinned in `data/series.toml`.
'''
                (OUT / f"{hid}-{slug}.md").write_text(body)
    print(n, "hypotheses up to", f"H-{n:04d}")


if __name__ == "__main__":
    main()
