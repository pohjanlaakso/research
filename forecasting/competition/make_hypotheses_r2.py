#!/usr/bin/env python3
"""Write round two's hypothesis files from settings_r2.toml (proposal approved by Tatu,
2026-12-14; docs/design/round2-ml-proposal.md).

    python forecasting/competition/make_hypotheses_r2.py

Every round-two competitor against B1 and against the benchmark, per target and horizon
group; one Holm family per comparison (as round one). A3 against B1 is already
registered (H-0037..H-0048) and is not repeated. Run once, at registration, before any
round-two result.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SETTINGS = ROOT / "forecasting" / "competition" / "settings.toml"
SETTINGS_R2 = ROOT / "forecasting" / "competition" / "settings_r2.toml"
OUT = ROOT / "hypotheses"

from make_hypotheses import B1, NAMES, PANEL, TARGETS  # noqa: E402  (same directory)

NAMES = {**NAMES, "R2FINAL": "the round-two final combination", "FINAL": "the round-one final combination"}
C2_NAMES = {"Z": "zero-shot", "H": "hybrid on B1's errors"}


def series_of(m: str) -> list[str]:
    if m in ("A3", "C1", "F1", "F2", "F3"):
        return PANEL
    if m.startswith("C2Z"):
        return []                      # the target's own history only (plus covariates from PANEL where accepted)
    if m.startswith("C2H") or m == "B1":
        return B1
    return []


def label(m: str, s2: dict) -> str:
    if m.startswith("C2"):
        cand = {c["code"]: c["name"] for c in s2["models"]["C2"]["candidates"]}[m[4:]]
        return f"{m} ({cand}, {C2_NAMES[m[2]]})"
    return NAMES.get(m, m)


def main() -> None:
    s = tomllib.loads(SETTINGS.read_text())
    s2 = tomllib.loads(SETTINGS_R2.read_text())
    sha = hashlib.sha256(SETTINGS.read_bytes()).hexdigest()
    sha2 = hashlib.sha256(SETTINGS_R2.read_bytes()).hexdigest()
    today = dt.date.today().isoformat()
    r2 = s2["round2"]
    comps = []
    for m in ["A3", "C1", *r2["new_models"], *r2["c2_competitors"]]:
        for inc in r2["incumbents"]:
            if (m, inc) != ("A3", "B1"):
                comps.append((m, inc))
    comps += [("R2FINAL", "BENCH"), ("R2FINAL", "FINAL")]
    n = max(int(p.name[2:6]) for p in OUT.glob("H-*.md"))
    if n != 240:
        raise SystemExit(f"expected round one's H-0240 as the last hypothesis, found H-{n:04d}")
    for chal, inc in comps:
        fam = f"r2-{chal.lower()}-vs-{inc.lower()}"
        c2 = chal.startswith("C2")
        for tgt, (lab, qna) in TARGETS.items():
            for g, steps in s["groups"].items():
                n += 1
                hid = f"H-{n:04d}"
                slug = f"{fam}-{tgt.lower().replace('_', '-')}-{g}"
                every = sorted({x for v in (PANEL, B1) for x in v})
                ser = sorted({qna, *(every if chal == "R2FINAL" else series_of(chal)),
                              *(every if inc in ("FINAL",) else series_of(inc))})
                origins = ("clean origins only (after the candidate's stated training-data cut-off, "
                           "settings_r2.toml [contamination]); fewer than 8 clean origins with complete "
                           f"outcomes of steps {steps[0]}-{steps[-1]}: untestable, no decision"
                           if c2 else f"origins {s['backtest']['first_origin']}-{s['backtest']['last_origin']} "
                           f"with every outcome of steps {steps[0]}-{steps[-1]} published")
                pred = ("no direction recorded before testing" if inc == "FINAL" else
                        "challenger lower loss" if chal == "R2FINAL" else
                        {"nowcast": "challenger lower loss (literature: machine learning strongest early)",
                         "short": "no direction from the literature",
                         "medium": "no gain expected (literature: standard models stronger one to three years out)"}[g])
                title = f"R2 {label(chal, s2)} vs {inc}: {lab}, {g} horizons"
                body = f'''+++
id = "{hid}"
title = "{title}"
registered = "{today}"
status = "registered"

statement = "{label(chal, s2)} has a lower mean scaled absolute forecast error than {label(inc, s2)} for Finland's {lab} ({tgt}), steps {steps[0]}-{steps[-1]} after the last published quarter, expanding-window backtest"
prediction = "{pred}"
series = {ser!r}
sample = "{origins}; estimation from {s['backtest']['estimation_start']} (or the first quarter all series exist), expanding window; the {s['backtest']['rolling_quarters']}-quarter rolling window is reported as robustness, not used in the decision"
transforms = "log levels of {tgt} as built by features/specs.toml; model inputs as in forecasting/competition/settings_r2.toml; every transform fitted inside each estimation window (design v5 section 8.4)"
test = "one-sided Diebold-Mariano with HLN correction on mean scaled absolute errors over the group's steps, settings in forecasting/competition/settings.toml sha256 {sha} and forecasting/competition/settings_r2.toml sha256 {sha2}"
decision_rule = "{s['test']['decision_rule']}"
alpha = {s['test']['alpha']}
family = "{fam}"

alternatives_considered = "a win can come from the window (checked by the rolling-window result), from revisions in the single pinned vintage, or, for C2, from pretraining data that overlaps the backtest (handled by the clean-origin rule)"
+++

# {hid}: {title}

## Rationale

Round-two proposal (`docs/design/round2-ml-proposal.md`), approved by Tatu on 2026-12-14:
every machine-learning competitor faces B1 and the benchmark head to head at every horizon.
Challenger: {label(chal, s2)}. Incumbent: {label(inc, s2)}. Family `{fam}`: this comparison
for the four targets and the three horizon groups, Holm-adjusted together.

## Data needed

All series listed are pinned in `data/series.toml`.{" C2 model weights are pinned by revision and sha256 in forecasts/competition/c2/lock.toml before any C2 forecast." if c2 else ""}
'''
                (OUT / f"{hid}-{slug}.md").write_text(body)
    print(n, "hypotheses up to", f"H-{n:04d}")


if __name__ == "__main__":
    main()
