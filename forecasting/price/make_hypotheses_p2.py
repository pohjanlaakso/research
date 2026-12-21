#!/usr/bin/env python3
"""Write the P2 round's hypothesis files H-1401..H-1502 from settings_p2.toml
(Tatu, 2026-12-16 and 2026-12-21). Run once, before any score of the round.

    python forecasting/price/make_hypotheses_p2.py
"""
from __future__ import annotations

import datetime as dt
import hashlib
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SETTINGS = ROOT / "forecasting" / "price" / "settings_p2.toml"
OUT = ROOT / "hypotheses"
FIRST = 1401
LABELS = {"FI_EXP_PRICE_SA": "export price deflator", "FI_IMP_PRICE_SA": "import price deflator",
          "FI_EXP_VOL_SA": "export volume", "FI_IMP_VOL_SA": "import volume"}
NAMES = {
    "BENCH": "BENCH (the univariate benchmark ensemble)",
    "A2": "A2 (mixed-frequency dynamic factor model)",
    "A3": "A3 (factors plus macroeconomic random forest)",
    "C1": "C1 (LSTM network)",
    "E1": "E1 (unobserved-components model)",
    "R2FINAL": "R2FINAL (the round-two final combination)",
    "B1-CPB-L2": "B1-CPB-L2 (the baseline Bayesian VAR)",
}
SERIES = ["FI_QNA_EXP_Q", "FI_QNA_IMP_Q"]


def settings() -> dict:
    return tomllib.loads(SETTINGS.read_text())


def tests() -> list[tuple[str, str, str, str, str, str]]:
    """(H id, family, challenger, opponent, target, group) in registration order."""
    r = settings()["round"]
    out, n = [], FIRST - 1
    for fam, tgts, opps in (("p2-price", r["price_targets"], r["price_opponents"]),
                            ("p2-volume", r["volume_targets"], r["volume_opponents"])):
        for c in r["challengers"]:
            for o in opps:
                if c == o:
                    continue
                for t in tgts:
                    for g in r["groups"]:
                        n += 1
                        out.append((f"H-{n:04d}", fam, c, o, t, g))
    return out


def main() -> None:
    s = settings()
    r, t = s["round"], s["test"]
    sha = hashlib.sha256(SETTINGS.read_bytes()).hexdigest()
    if any(OUT.glob("H-*-p2-*.md")):
        raise SystemExit("the P2 round is already registered")
    today = dt.date.today().isoformat()
    o0, o1 = r["decision_origins"]
    rows = tests()
    for hid, fam, chal, opp, tgt, g in rows:
        steps = r["groups"][g]
        lab = LABELS[tgt]
        size = sum(1 for x in rows if x[1] == fam)
        slug = f"p2-{chal.lower()}-vs-{opp.lower()}-{tgt.lower().replace('_', '-')}-{g}"
        how = (" Its price forecast is implied: " + r["implied_price"] + "."
               if "PRICE" in tgt and chal != "BENCH" else "")
        body = f'''+++
id = "{hid}"
title = "P2 round {chal} vs {opp}: {lab}, {g} horizons"
registered = "{today}"
status = "registered"

statement = "{NAMES[chal]} has a lower mean scaled absolute forecast error than {NAMES[opp]} for Finland's {lab} ({tgt}), steps {steps[0]}-{steps[-1]} after the last published quarter, expanding-window backtest"
prediction = "no direction recorded before testing"
series = {SERIES!r}
sample = "decision origins {o0}-{o1} with every outcome of steps {steps[0]}-{steps[-1]} published; expanding window; the 40-quarter rolling window and the holdout origins {r['holdout_origins'][0]}-{r['holdout_origins'][1]} are reported, not used in the decision; all forecasts are cached backtest outputs named in the settings (no model re-estimated)"
transforms = "{tgt}: {r['target_definition']}.{how}"
test = "{t['test']}; settings forecasting/price/settings_p2.toml sha256 {sha}"
decision_rule = "{t['decision_rule']}"
alpha = {t['alpha']}
family = "{fam}"

alternatives_considered = "a win can come from cached forecasts produced with code of other branches and other pinned vintages of the inputs, from revisions in the single pinned QNA vintage (not reproduced), from implied prices inheriting value/volume errors that happen to cancel, or from luck across {size} tests (Holm guards the last)"
+++

# {hid}: P2 round {chal} vs {opp}, {lab}, {g} horizons

## Rationale

Tatu asked on 2026-12-16 to score the price top-10 contenders in one registered round
with a multiple-testing correction, and on 2026-12-21 to finish every agreed forecasting
task. Rounds one and two scored these models on values and volumes against the old B1
only; this round scores them against the baseline B1-CPB-L2 (and BENCH on prices).

## Data needed

FI_QNA_EXP_Q and FI_QNA_IMP_Q (outcomes), pinned in `data/series.toml`. Forecasts:
`forecasts/price/challengers_p2/` and `forecasts/price/opponents/` (sha256 in the settings).
'''
        (OUT / f"{hid}-{slug}.md").write_text(body)
    print(f"wrote {rows[0][0]}..{rows[-1][0]} ({len(rows)} files)")


if __name__ == "__main__":
    main()
