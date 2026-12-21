"""Round-two and model-choice sections of the report page (used by r1_page.py).

Every number is read from results/results.json (comp.r2.*, written by
forecasts/competition/r2_expanding.py and r2_rolling.py); the model-choice table states
who made each choice, from the settings files and the decisions recorded in them.
"""
from __future__ import annotations

import html
import json
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ALPHA = tomllib.loads((ROOT / "forecasting" / "competition" / "settings.toml").read_text())["test"]["alpha"]
TARGETS = [("FI_EXP_VOL_SA", "Export volume"), ("FI_EXP_VAL_SA", "Export value"),
           ("FI_IMP_VOL_SA", "Import volume"), ("FI_IMP_VAL_SA", "Import value")]
GROUPS = [("nowcast", "now"), ("short", "short"), ("medium", "medium")]
ORDER = ["B1", "E1", "FINAL", "A2", "A3", "C1", "F1", "F2", "F3", "R2FINAL"]
NAMES = {"B1": "B1 Bayesian VAR (round one)", "E1": "E1 unobserved components (round one)",
         "FINAL": "Round-one combination", "A2": "A2 dynamic factor model", "A3": "A3 macro random forest",
         "C1": "C1 LSTM network", "F1": "F1 boosted trees", "F2": "F2 quantile forest",
         "F3": "F3 sparse-group lasso MIDAS", "R2FINAL": "Round-two combination"}
C2N = {"CHR": "Chronos-2", "TFM": "TimesFM 2.5", "MOI": "Moirai 2.0", "TOT": "Toto 1.0", "TST": "Timestral 209M"}


def tag(k):
    return f'<span class="tag">{k}</span>'


def _res():
    return json.loads((ROOT / "results" / "results.json").read_text())["results"]


def _v(res, k):
    x = res.get(k)
    return None if x is None else float(x["value"])


def models_present(res, w="expanding"):
    pre = f"comp.r2.{w}.FI_EXP_VOL_SA."
    ms = {k[len(pre):].split(".")[0] for k in res if k.startswith(pre) and k.endswith(".nowcast.ratio")}
    c2 = sorted(m for m in ms if m.startswith("C2"))
    return [m for m in ORDER if m in ms] + c2


def _name(m):
    """C2 rows carry the contamination label settings_r2.toml [contamination] requires."""
    return NAMES.get(m) or (f"{m[:3]} {C2N.get(m[4:], m[4:])}, {'zero-shot' if m[2] == 'Z' else 'hybrid'} "
                            "(possibly contaminated)")


def _names(ms):
    return " and ".join(_name(m) for m in ms)


def growth_table(res) -> str:
    """Annual growth of the live forecast: round-two combination against round one's."""
    rows = []
    for t, n in TARGETS:
        pre2, pre1 = f"comp.r2.expanding.{t}.R2FINAL.", f"comp.r1.expanding.{t}.FINAL."
        years = sorted({k[len(pre2):].split(".")[0] for k in res if k.startswith(pre2) and k.endswith(".growth_pct")})
        for y in years:
            a, b = _v(res, f"{pre2}{y}.growth_pct"), _v(res, f"{pre1}{y}.growth_pct")
            rows.append(f"<tr><td class=\"tl\">{html.escape(n)}</td><td>{y}</td>"
                        f"<td>{'' if a is None else f'{a:.2f}'}</td><td>{'' if b is None else f'{b:.2f}'}</td></tr>")
    return (f"<p>{tag('MODEL')}Annual growth of the live forecast, %, round-two combination against round "
            "one's (the origin year mixes observed and forecast quarters).</p><div class=\"scroll\"><table>"
            "<tr><th class=\"tl\">Target</th><th>Year</th><th>Round two</th><th>Round one</th></tr>"
            + "".join(rows) + "</table></div>")


def ratio_table(res, w="expanding") -> str:
    ms = models_present(res, w)
    head = "<tr><th class=\"tl\">Model</th>" + "".join(
        f"<th colspan=\"3\">{html.escape(n)}</th>" for _, n in TARGETS) + "</tr>"
    sub = "<tr><th></th>" + "".join(f"<th>{g}</th>" for _ in TARGETS for _, g in GROUPS) + "</tr>"
    rows = []
    for m in ms:
        name = _name(m)
        cells = []
        for t, _ in TARGETS:
            for g, _ in GROUPS:
                v = _v(res, f"comp.r2.{w}.{t}.{m}.{g}.ratio")
                cls = "" if v is None else (" class=\"lt\"" if v < 1 else (" class=\"gt\"" if v > 1.1 else ""))
                cells.append(f"<td{cls}>{'' if v is None else f'{v:.3f}'}</td>")
        rows.append(f"<tr><td class=\"tl\">{html.escape(name)}</td>{''.join(cells)}</tr>")
    return f"<div class=\"scroll\"><table>{head}{sub}{''.join(rows)}</table></div>"


def rejected(res) -> list[str]:
    pre = "comp.r2.expanding.test."
    tn, gn = dict(TARGETS), {"nowcast": "one to two quarters ahead", "short": "three to five quarters ahead",
                             "medium": "six to thirteen quarters ahead"}
    out = []
    for k in sorted(res):
        if k.startswith(pre) and k.endswith(".holm") and res[k]["value"] < ALPHA:
            comp, tgt, grp, _ = k[len(pre):].split(".")
            chal, inc = comp.split("_vs_")
            inc_n = "the benchmark" if inc == "BENCH" else _name(inc).lower() if inc in ("FINAL",) else _name(inc)
            out.append(html.escape(f"{_name(chal).lower() if chal == 'R2FINAL' else _name(chal)} beats {inc_n}, "
                                   f"{tn[tgt].lower()}, {gn[grp]} (Holm p {res[k]['value']:.3f})"))
    return out


def round2(res=None) -> str:
    res = res or _res()
    ms = [m for m in models_present(res) if m not in ("B1", "E1", "FINAL")]
    if not ms:
        return f"<p>{tag('OBS')}Round two has no scored results yet.</p>"
    n_groups = int(_v(res, "comp.r2.expanding.summary.groups"))
    below = {m: int(_v(res, f"comp.r2.expanding.summary.{m}.below_bench_groups") or 0) for m in ms}
    top = max(below.values())
    best = [m for m in ms if below[m] == top]
    below_r = {m: int(_v(res, f"comp.r2.rolling.summary.{m}.below_bench_groups") or 0) for m in ms
               if _v(res, f"comp.r2.rolling.summary.{m}.below_bench_groups") is not None}
    top_r = max(below_r.values()) if below_r else None
    best_r = [m for m in ms if below_r.get(m) == top_r]
    rej = _v(res, "comp.r2.expanding.summary.provisional_rejections")
    clean = [int(_v(res, f"comp.r2.expanding.c2.{c}.clean_origins")) for c in C2N
             if _v(res, f"comp.r2.expanding.c2.{c}.clean_origins") is not None]
    missing = [m for m in ("A2", "A3", "C1", "F1", "F2", "F3") if m not in ms]
    p = [f"<p>{tag('MODEL')}Ratio of each model's mean scaled absolute error to the benchmark's, "
         "expanding window, same origins and horizon groups as round one (now: one to two quarters ahead, "
         "short: three to five, medium: six to thirteen). Below 1 (green) beats the benchmark; above 1.1 is "
         "shown in red. Round-one rows are repeated for reference.</p>",
         ratio_table(res),
         f"<p>{tag('MODEL')}Most groups below the benchmark, expanding window: "
         f"{html.escape(_names(best))}, {top} of {n_groups}. "
         f"The round-two combination beats it in {below.get('R2FINAL', 0)} of {n_groups}."
         + (f" Rolling window: {html.escape(_names(best_r))}, {top_r} of {n_groups}; the round-two "
            f"combination {below_r.get('R2FINAL', 0)} of {n_groups}." if best_r else "") + "</p>",
         "<details><summary>Same table, 40-quarter rolling window</summary>" + ratio_table(res, "rolling")
         + "</details>",
         growth_table(res)]
    if rej is not None:
        p.append(f"<p>{tag('MODEL')}Provisional registered tests (one-sided DM-HLN, Holm within each "
                 f"comparison's twelve): {int(rej)} rejection{'s' if int(rej) != 1 else ''} at 5%"
                 + (": " + "; ".join(rejected(res)) if rej else "")
                 + ". They become the formal results once the registration is merged (the two-PR rule).</p>")
    cov = {}
    for m in ("F2", "C1", "R2FINAL"):
        v = [_v(res, f"comp.r2.expanding.{t}.{m}.{g}.cov80") for t, _ in TARGETS for g, _ in GROUPS]
        v = [x for x in v if x is not None]
        if v:
            cov[m] = (min(v), max(v))
    if cov:
        p.append(f"<p>{tag('MODEL')}Share of outcomes inside the 80% interval, range over the twelve target and "
                 "horizon groups (expanding window): " + "; ".join(
                     f"{html.escape(_name(m))} {lo:.0f}% to {hi:.0f}%" for m, (lo, hi) in cov.items())
                 + ". The combination's interval is the empirical-quantile method still waiting for your "
                 "review.</p>")
    if clean and all(c == 0 for c in clean):
        p.append(f"<p>{tag('OBS')}No foundation model's card states a training-data cut-off for all its "
                 "training data (notes/evidence/c2-model-cards.md), so under the rule you approved every origin "
                 f"counts as possibly contaminated: clean origins per candidate {', '.join(map(str, clean))}. "
                 f"{tag('INTERP')}The C2 rows are descriptive only, may be flattered by what the models saw in "
                 "training, and none of their registered tests can be decided.</p>")
    if missing:
        p.append(f"<p>{tag('OBS')}Not yet scored: {', '.join(missing)}.</p>")
    return "".join(p)


CHOICES = [
    # (area, choice, decided by, status)
    ("Targets", "Export and import volumes and values from the quarterly national accounts, seasonally adjusted, 13 quarters ahead", "Tatu", "approved 2026-12-10"),
    ("Benchmark", "Equal-weight ensemble of ARIMA, AR and ETS (first forecast round)", "Tatu", "approved 2026-12-11"),
    ("Standard models", "B1 Bayesian VAR with import drivers, B2 error-correction equations, B3 threshold ECM, E1 unobserved components", "Tatu", "approved 2026-12-11"),
    ("E1 estimation", "Cycle period and damping on a fixed grid by profile likelihood", "Tatu", "approved 2026-12-14"),
    ("Customs data", "Seasonal adjustment with robust STL per origin, inside each window", "Tatu", "approved 2026-12-11"),
    ("Frontier models, round one", "C3 boosting on B2's errors; D1 to D3 principal components, ridge, lasso", "Tatu", "approved 2026-12-11"),
    ("Round-two models", "A3, C1, F1, F2, F3 and five foundation models, each against B1 and the benchmark", "Tatu", "approved 2026-12-14"),
    ("Contamination rule", "Foundation models decided on clean origins only; no stated cut-off means no clean origin", "Tatu", "approved 2026-12-14"),
    ("Weight host", "Model weights only from huggingface.co, at pinned revisions", "Tatu", "approved 2026-12-14"),
    ("Tests", "One-sided DM-HLN, Holm within each comparison's twelve tests, expanding window decides, 40-quarter rolling window as robustness", "Tatu", "approved 2026-12-11"),
    ("Combination", "Real-time membership: a model enters at a step if its past error beats the benchmark's; equal weights", "Tatu", "approved 2026-12-08 and 2026-12-11"),
    ("Recompute tolerance", "Model figures must recompute to four decimals (relative)", "Tatu", "approved 2026-12-14"),
    ("Combination interval", "80% interval from the combination's own past log errors (empirical quantiles)", "Claude", "for your review"),
    ("Library versions", "numpy, pandas, scipy, scikit-learn, statsmodels pinned to the versions GitHub installs", "Claude", "for your review"),
    ("A2 layout", "One factor model for all four targets (they share the monthly panel); standardised inside each window; starts when every series exists", "Claude", "for your review"),
    ("A3 implementation", "Own random-forest code (not the PyPI package); pooled per horizon group with the step as a state variable; k and r tuned with the forest's linear core, then the ridge penalty with the forest; split points at deciles; bootstrap in blocks of eight quarters; tuning only with at least 30 training rows", "Claude", "for your review"),
    ("F1 settings", "Tuning only with at least 20 training rows; otherwise depth 2 and 100 trees", "Claude", "for your review"),
    ("F1 and F2 features", "Three monthly changes per indicator as published at each quarter's own cut-off; unpublished months stay missing (F1) or take the window's median (F2)", "Claude", "for your review"),
    ("F3 solver", "FISTA with at most 1,000 iterations per penalty, warm starts along the penalty path", "Claude", "for your review"),
    ("C1 layout", "Sequences of eight quarters built from F1's feature row (it adds last quarter's growth and the year-on-year rate to the proposal's monthly values), squared-error training loss, absolute-error early stopping; runs on GitHub", "Claude", "for your review"),
    ("C1 interval", "Ensemble spread plus residual quantiles. Residuals come from the last validation quarters, which also chose the network size and stopped training; at early origins with fewer than five validation residuals they are in-sample residuals, so those early intervals are too narrow", "Claude", "for your review"),
    ("Foundation models", "Univariate only, no indicator covariates (an amendment to the registration, made after the first results); Toto Open Base 1.0 because no Toto 2.0 checkpoint could be confirmed; Timestral at its largest open size", "Claude", "for your review"),
    ("Foundation-model hybrid", "Forecasts the next 13 of B1's one-step errors and adds the k-th to B1's k-step forecast (the registration's wording); needs eight known errors, else it equals B1. A k-step error is closer to a sum of one-step errors, so this mapping needs your decision", "Claude", "for your review"),
    ("Moirai environment", "Its package (uni2ts) installs older numpy, pandas and scipy than the pinned versions; its run used those", "Claude", "for your review"),
    ("Round-two combination", "Round-one rule over A2, A3, B1-B3, C1, C3, D1-D3, E1, F1-F3; foundation models excluded (possible contamination)", "Claude", "for your review"),
    ("Recompute of round two", "CI checks round two's backtest files against their check sums instead of rerunning them (the reruns take over an hour)", "Claude", "for your review"),
    ("Not built", "A1 bridge pool, A3's LGB+ variant and the B1 variants (Student-t, outlier volatility, growth, CPB) are registered but not built; their tests stay open", "Claude", "for your review"),
    ("Fixes after first results", "After code review: A3's bootstrap now draws whole quarters, F3's penalty grid starts at the exact zero boundary, C1's interval adds residual quantiles as registered; A3, F3 and C1 were rerun", "Claude", "for your review"),
]


def choices() -> str:
    rows = "".join(
        f"<tr><td class=\"tl\">{html.escape(a)}</td><td class=\"tl\">{html.escape(c)}</td>"
        f"<td class=\"tl\">{html.escape(who)}</td><td class=\"tl{' gt' if st == 'for your review' else ''}\">{html.escape(st)}</td></tr>"
        for a, c, who, st in CHOICES)
    n_rev = sum(st == "for your review" for *_, st in CHOICES)
    return (f"<p>{tag('OBS')}Every modelling choice behind the forecasts, who made it and whether you have "
            f"approved it. {n_rev} of {len(CHOICES)} are my choices that you have not reviewed yet (in red).</p>"
            "<div class=\"scroll\"><table class=\"stack\"><tr><th class=\"tl\">Area</th><th class=\"tl\">Choice</th>"
            f"<th class=\"tl\">Decided by</th><th class=\"tl\">Status</th></tr>{rows}</table></div>")


def lede(res=None) -> str:
    res = res or _res()
    rej = _v(res, "comp.r2.expanding.summary.provisional_rejections")
    n = _v(res, "comp.r2.expanding.summary.groups")
    a2 = _v(res, "comp.r2.expanding.summary.A2.below_bench_groups")
    c1 = _v(res, "comp.r2.expanding.summary.C1.below_bench_groups")
    r2 = _v(res, "comp.r2.expanding.summary.R2FINAL.below_bench_groups")
    rej_keys = [k for k in res if k.startswith("comp.r2.expanding.test.") and k.endswith(".holm")
                and res[k]["value"] < ALPHA]
    if None in (rej, n, a2, c1, r2):
        return ""
    return (f"</p><p class=\"lede\">{tag('MODEL')}Round two added machine-learning and factor models "
            "(see <a href=\"#round2\">Round two</a>). The dynamic factor model and the LSTM network beat the "
            f"benchmark in {int(a2)} and {int(c1)} of {int(n)} target and horizon groups, the round-two "
            f"combination in {int(r2)}; provisionally, {int(rej)} registered tests reject"
            + (" (all of them for the value targets)" if rej and all("_VAL_" in k for k in rej_keys) else "")
            + ". Every model choice, and which ones you have not reviewed, is listed under "
            "<a href=\"#choices\">Model choices</a>.")
