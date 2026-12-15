#!/usr/bin/env python3
"""Write round four's hypothesis files for one block of the variable screen
(settings_r4.toml, Tatu 2026-12-15).

    python forecasting/competition/make_hypotheses_r4.py <block>

Every test of the block that is not marked untestable gets twelve hypotheses (four targets x
three horizon groups) against the incumbent the sequential rule of settings_r4.toml
[protocol] gives at that step; one Holm family per test. Run once per block, before any
result of that block.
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
OUT = ROOT / "hypotheses"

from make_hypotheses_r3 import B1_SERIES, TARGETS  # noqa: E402  (same directory)

SERIES = {  # extra pinned series each test reads, beyond B1's
    "S0": [], "R1": [], "R2": [], "V02": ["EA_EUROSTAT_EURUSD_M"],
    "V01": ["EA_EUROSTAT_EURUSD_M"], "V03": ["EA_EUROSTAT_EURUSD_M"],
    "V04": ["FI_IMF_IMTS_EXP_BY_PARTNER_A"], "V05": ["FI_EUROSTAT_BS_INDUSTRY_M"],
    "V06": ["FI_TULLI_SITC1_M", "FI_TULLI_SITC1_HIST_M", "FI_PRICE_EXPIMP_M"],
    "V07": ["FI_TULLI_SITC1_M", "FI_TULLI_SITC1_HIST_M", "FI_PRICE_EXPIMP_M"],
    "V08": ["FI_PRICE_EXPIMP_M"], "V09": ["FI_PRICE_EXPIMP_M"],
    "V11": ["EA_EUROSTAT_EURUSD_M"], "V12": ["EA_EUROSTAT_EURUSD_M", "WORLD_IMF_COMMODITY_INDEX_M"],
    "V13": ["EA_EUROSTAT_EURUSD_M", "WORLD_IMF_COMMODITY_INDEX_M"], "V14": [],
    "V15": ["EA_EUROSTAT_EURUSD_M"], "V16": ["FI_STATFIN_NEW_ORDERS_M"], "V17": ["FI_EUROSTAT_TURNOVER_NDOM_M"],
    "V18": ["PARTNERS_OECD_CLI_M"], "V19": ["PARTNERS_EUROSTAT_BS_INDUSTRY_M"], "V20": [],
    "V22": [], "V27": [], "V29": [], "V30": ["FI_BIS_EER_M"],
    "V31": [], "V32": [], "V45": [], "V48": ["FI_WTO_SERV_EXP_Q"],
}
# block one's accepted changes stay in every later model: their series are read too
CARRIED = {1: [], 2: ["EA_EUROSTAT_EURUSD_M", "FI_PRICE_EXPIMP_M"],
           3: ["EA_EUROSTAT_EURUSD_M", "FI_PRICE_EXPIMP_M", "WORLD_IMF_COMMODITY_INDEX_M"],
           4: ["EA_EUROSTAT_EURUSD_M", "FI_PRICE_EXPIMP_M", "WORLD_IMF_COMMODITY_INDEX_M", "FI_BIS_EER_M"],
           5: ["EA_EUROSTAT_EURUSD_M", "FI_PRICE_EXPIMP_M", "WORLD_IMF_COMMODITY_INDEX_M", "FI_BIS_EER_M"]}


def main() -> None:
    block = int(sys.argv[1])
    s = tomllib.loads(SETTINGS.read_text())
    s4 = tomllib.loads(SETTINGS_R4.read_text())
    files = [SETTINGS_R4] + ([] if block == 1 else
                             [ROOT / "forecasting" / "competition" / f"settings_r4_b{block}.toml"])
    tests = (s4 if block == 1 else tomllib.loads(files[-1].read_text()))[f"block{block}"]
    shas = ", ".join(f"{f.relative_to(ROOT)} sha256 {hashlib.sha256(f.read_bytes()).hexdigest()}"
                     for f in [SETTINGS, *files])
    a, b = s4["protocol"]["decision_origins"]
    today = dt.date.today().isoformat()
    n = max(int(p.name[2:6]) for p in OUT.glob("H-*.md"))
    for t in tests:
        if "untestable" in t:
            continue
        fam = f"r4-{t['id'].lower()}-vs-incumbent"
        if any(OUT.glob(f"H-*-{fam}-*.md")):
            raise SystemExit(f"{t['id']} is already registered")
        for tgt, (lab, qna) in TARGETS.items():
            for g, steps in s["groups"].items():
                n += 1
                hid = f"H-{n:04d}"
                slug = f"{fam}-{tgt.lower().replace('_', '-')}-{g}"
                ser = sorted({qna, *B1_SERIES, "WORLD_CPB_WTM_M", *SERIES[t["id"]], *CARRIED.get(block, [])})
                aimed = "all four targets" if t["aimed"] == "all" else ", ".join(t["aimed"])
                title = f"R4 {t['id']} ({t['change'][:60]}) vs incumbent: {lab}, {g} horizons"
                body = f'''+++
id = "{hid}"
title = "{title.replace('"', "'")}"
registered = "{today}"
status = "registered"

statement = "The challenger of round-four test {t['id']} (the incumbent with this change: {t['change'].replace('"', "'")}) has a lower mean scaled absolute forecast error than the incumbent for Finland's {lab} ({tgt}), steps {steps[0]}-{steps[-1]} after the last published quarter, expanding-window backtest; the incumbent is the model the sequential rule of settings_r4.toml [protocol] gives at this test"
prediction = "aimed at: {aimed}; no direction recorded for the other targets"
series = {ser!r}
sample = "decision origins {a}-{b} with the outcome of steps {steps[0]}-{steps[-1]} published; the last eight origins are a holdout used by no decision; estimation from the later of 2000Q1 and the first quarter all the model's variables are observed, expanding window; the {s['backtest']['rolling_quarters']}-quarter rolling window is reported as robustness"
transforms = "{tgt}: as settings_r3.toml [targets]; model inputs as settings_r4.toml block {block}, test {t['id']}; every transform fitted inside each estimation window"
test = "one-sided Diebold-Mariano with HLN correction on mean scaled absolute errors over the group's steps; settings {shas}"
decision_rule = "{s['test']['decision_rule']}; the variable is kept or dropped by the acceptance rule of settings_r4.toml [protocol], not by this test"
alpha = {s['test']['alpha']}
family = "{fam}"

alternatives_considered = "a win can come from the shorter or longer estimation sample the change implies, from the window (checked by the rolling window), or from revisions in the single pinned vintage; with about fifty sequential tests on the same origins some wins are chance, which the holdout checks"
+++

# {hid}: {title}

## Rationale

Round four, block {block} (`forecasting/competition/settings_r4.toml`): Tatu asked on
2026-12-15 for every candidate of the BVAR variable long-list to be tested, most valuable
first. Test `{t['id']}` (long-list rank {t['rank']}): {t['change']}. Family `{fam}`: this
test's four targets and three horizon groups, Holm-adjusted together.

## Data needed

All series listed are pinned in `data/series.toml`.
'''
                (OUT / f"{hid}-{slug}.md").write_text(body)
    print("hypotheses up to", f"H-{n:04d}")


if __name__ == "__main__":
    main()
