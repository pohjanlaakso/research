"""Round-three section of the report page (used by r1_page.py): B1 variants against B1 on
volumes and prices.

Every number is read from results/results.json (comp.r3.*, written by
forecasts/competition/r3_expanding.py and r3_rolling.py).
"""
from __future__ import annotations

import html
import json
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ALPHA = tomllib.loads((ROOT / "forecasting" / "competition" / "settings.toml").read_text())["test"]["alpha"]
TARGETS = [("FI_EXP_VOL_SA", "Export volume"), ("FI_IMP_VOL_SA", "Import volume"),
           ("FI_EXP_PRICE_SA", "Export price"), ("FI_IMP_PRICE_SA", "Import price")]
GROUPS = [("nowcast", "now"), ("short", "short"), ("medium", "medium")]
ORDER = ["B1-CPB", "B1-L2", "B1-TOT", "B1-PLR", "B1-PLR-D", "B1-RE", "B1-EXT", "B1-ALL", "BENCH"]
NAMES = {"B1-CPB": "CPB foreign demand (BIS-weighted regional imports)",
         "B1-L2": "Two lags instead of four",
         "B1-TOT": "Terms of trade in place of the import price",
         "B1-PLR": "Prior for the long run (Giannone, Lenza, Primiceri)",
         "B1-PLR-D": "Prior for the long run plus drifting trend (market share)",
         "B1-RE": "Ragged edge (months of the next quarter)",
         "B1-EXT": "ECB-standard extra variables",
         "B1-ALL": "All of the above together",
         "BENCH": "Univariate benchmark (price targets only)"}
GN = {"nowcast": "one to two quarters ahead", "short": "three to five quarters ahead",
      "medium": "six to thirteen quarters ahead"}


def tag(k):
    return f'<span class="tag">{k}</span>'


def _res():
    return json.loads((ROOT / "results" / "results.json").read_text())["results"]


def _v(res, k):
    x = res.get(k)
    return None if x is None else float(x["value"])


def models_present(res, w="expanding"):
    pre = f"comp.r3.{w}."
    ms = {k.split(".")[4] for k in res if k.startswith(pre) and k.endswith(".ratio_b1")}
    return [m for m in ORDER if m in ms]


def ratio_table(res, w="expanding") -> str:
    head = "<tr><th class=\"tl\">Change to B1</th>" + "".join(
        f"<th colspan=\"3\">{html.escape(n)}</th>" for _, n in TARGETS) + "</tr>"
    sub = "<tr><th></th>" + "".join(f"<th>{g}</th>" for _ in TARGETS for _, g in GROUPS) + "</tr>"
    rows = []
    for m in models_present(res, w):
        cells = []
        for t, _ in TARGETS:
            for g, _ in GROUPS:
                v = _v(res, f"comp.r3.{w}.{t}.{m}.{g}.ratio_b1")
                cls = "" if v is None else (" class=\"lt\"" if v < 1 else (" class=\"gt\"" if v > 1.1 else ""))
                cells.append(f"<td{cls}>{'' if v is None else f'{v:.3f}'}</td>")
        rows.append(f"<tr><td class=\"tl\">{html.escape(NAMES[m])}</td>{''.join(cells)}</tr>")
    return f"<div class=\"scroll\"><table>{head}{sub}{''.join(rows)}</table></div>"


def tot_table(res) -> str:
    rows = []
    for m in ["B1", *[m for m in models_present(res) if m != "BENCH"]]:
        cells = []
        for w in ("expanding", "rolling"):
            b = [_v(res, f"comp.r3.{w}.tot.B1.{g}.mae") for g, _ in GROUPS]
            for (g, _), bb in zip(GROUPS, b):
                v = _v(res, f"comp.r3.{w}.tot.{m}.{g}.mae")
                cls = "" if v is None or bb is None or m == "B1" else (" class=\"lt\"" if v < bb else "")
                cells.append(f"<td{cls}>{'' if v is None else f'{v:.2f}'}</td>")
        name = "B1 as it is" if m == "B1" else NAMES[m]
        rows.append(f"<tr><td class=\"tl\">{html.escape(name)}</td>{''.join(cells)}</tr>")
    head = ("<tr><th class=\"tl\">Model</th><th colspan=\"3\">Expanding window</th><th colspan=\"3\">"
            "Rolling window</th></tr><tr><th></th>" + "".join(f"<th>{g}</th>" for _ in range(2) for _, g in GROUPS)
            + "</tr>")
    return f"<div class=\"scroll\"><table>{head}{''.join(rows)}</table></div>"


def rejected(res, w="expanding") -> list[str]:
    pre = f"comp.r3.{w}.test."
    tn = dict(TARGETS)
    out = []
    for k in sorted(res):
        if k.startswith(pre) and k.endswith(".holm") and res[k]["value"] < ALPHA:
            comp, tgt, grp, _ = k[len(pre):].split(".")
            chal, inc = comp.split("_vs_")
            inc_n = "the benchmark" if inc == "BENCH" else "B1"
            out.append(html.escape(f"{NAMES.get(chal, chal)} beats {inc_n}, {tn[tgt].lower()}, {GN[grp]} "
                                   f"(Holm p {res[k]['value']:.3f})"))
    return out


def round3(res=None) -> str:
    res = res or _res()
    ms = [m for m in models_present(res) if m != "BENCH"]
    if not ms:
        return f"<p>{tag('OBS')}Round three has no scored results yet.</p>"
    n = len(TARGETS) * len(GROUPS)
    better = {w: {m: _v(res, f"comp.r3.{w}.summary.{m}.better_than_b1_groups") for m in ms}
              for w in ("expanding", "rolling")}
    if None in better["expanding"].values():
        return f"<p>{tag('OBS')}Round three's expanding-window summary is not recorded yet.</p>"
    better = {w: {m: ("n/a" if v is None else int(v)) for m, v in d.items()} for w, d in better.items()}
    top = max(better["expanding"].values())
    best = [m for m in ms if better["expanding"][m] == top]
    p = [f"<p>{tag('OBS')}You asked to improve B1 first, and to forecast volumes and prices instead of "
         "values. Round three scores export and import volumes and export and import prices (national-accounts "
         "deflators). Each row changes one thing in B1; everything else stays as registered, except that the "
         "CPB variant's sample starts slightly earlier than B1's, because the CPB regional series reach further "
         "back than B1's shortest series. Registration came before any result.</p>",
         f"<p>{tag('MODEL')}Ratio of each variant's mean scaled absolute error to B1's, expanding window. "
         "Below 1 (green) means the change helps; above 1.1 is in red.</p>",
         ratio_table(res),
         f"<p>{tag('MODEL')}Groups where the change beats B1, out of {n}: "
         + "; ".join(f"{html.escape(NAMES[m])} {better['expanding'][m]} (rolling window "
                     f"{better['rolling'][m]})" for m in ms) + ".</p>",
         f"<p>{tag('MODEL')}Most groups beaten: {html.escape(' and '.join(NAMES[m].lower() for m in best))}, "
         f"{top} of {n}."
         + (f" {tag('INTERP')}It replaces B1's partner industrial production with what the partner regions "
            "actually import, which is closer to the demand Finnish exporters sell into." if best == ["B1-CPB"] else "")
         + "</p>",
         "<details><summary>Same table, 40-quarter rolling window</summary>" + ratio_table(res, "rolling")
         + "</details>"]
    rej = _v(res, "comp.r3.expanding.summary.provisional_rejections")
    if rej is not None:
        r = rejected(res)
        p.append(f"<p>{tag('MODEL')}Provisional registered tests, expanding window over the registered origins "
                 "(one-sided DM-HLN, Holm within each comparison's family of target and horizon groups): "
                 f"{int(rej)} rejection{'s' if int(rej) != 1 else ''} at {ALPHA * 100:g}%"
                 + (": " + "; ".join(r) if r else "") + ". They become formal once the registration is merged.</p>")
    bb = [_v(res, f"comp.r3.expanding.{t}.BENCH.{g}.ratio_b1") for t in ("FI_EXP_PRICE_SA", "FI_IMP_PRICE_SA")
          for g, _ in GROUPS]
    bb = [x for x in bb if x is not None]
    if bb:
        p.append(f"<p>{tag('MODEL')}On the two price targets the univariate benchmark beats B1 in "
                 f"{sum(x < 1 for x in bb)} of {len(bb)} horizon groups (benchmark row above; below 1 means the "
                 "benchmark is better than B1).</p>")
    p.append(f"<p>{tag('MODEL')}Terms of trade (export minus import price, in logs), reported but not tested: "
             "mean absolute error in log points times 100. Green is below B1's.</p>" + tot_table(res))
    notes = []
    k = _v(res, "comp.r3.expanding.diag.B1-PLR-D.kappa_near_zero_pct")
    if k is not None:
        notes.append(f"{tag('MODEL')}In the drifting-trend variant the data switch the trend off "
                     f"(kappa below 0.001) at {k:.0f}% of expanding-window origins."
                     + (f" {tag('INTERP')}So it mostly behaves like the plain long-run prior." if k > 50 else ""))
    ro = _v(res, "comp.r3.expanding.diag.B1-RE.origins_with_ragged_edge")
    if ro is not None and ro > 0:
        notes.append(f"{tag('MODEL')}The ragged-edge variant found a published month of the next quarter at "
                     f"{int(ro)} origins.")
    elif ro is not None:
        notes.append(f"{tag('MODEL')}The ragged-edge variant found a published month of the next quarter at "
                     f"{int(ro)} origins: under the registered cut-off (two months after the quarter) every "
                     "B1 monthly series is still at least one month behind, so this variant equals B1 and its "
                     "tests cannot be decided. A real ragged edge needs a later forecast date; that is your call.")
    if not {"B1-EXT", "B1-ALL"} & set(ms):
        notes.append(f"{tag('OBS')}Not yet run: the ECB-standard extra variables and the all-in variant. They "
                     "need the euro-dollar rate, which waits for your promote-vintage label on the pull request.")
    p.append("<ul>" + "".join(f"<li>{x}</li>" for x in notes) + "</ul>")
    p.append(step_b(res))
    return "".join(p)


NAMES_B = {"B1-CPB-L2": "CPB foreign demand with two lags", "B1-CPB-EXT": "CPB foreign demand plus ECB-standard variables"}


def step_b(res) -> str:
    """Round three step b: variants of the new baseline B1-CPB (settings_r3b.toml)."""
    pre = "comp.r3b.expanding."
    ms = [m for m in NAMES_B if any(k.startswith(pre) and f".{m}." in k and k.endswith(".ratio_inc") for k in res)]
    head = (f"<h3>New baseline: CPB foreign demand</h3><p>{tag('OBS')}You made the CPB variant the baseline for "
            "further tuning and asked to test two lags on top. That comparison was registered before it was run.</p>")
    if not ms:
        return head + f"<p>{tag('OBS')}Not scored yet.</p>"
    n = len(TARGETS) * len(GROUPS)
    hdr = "<tr><th class=\"tl\">Variant</th>" + "".join(
        f"<th colspan=\"3\">{html.escape(t)}</th>" for _, t in TARGETS) + "</tr>"
    sub = "<tr><th></th>" + "".join(f"<th>{g}</th>" for _ in TARGETS for _, g in GROUPS) + "</tr>"
    rows = []
    for w in ("expanding", "rolling"):
        for m in ms:
            cells = []
            for t, _ in TARGETS:
                for g, _ in GROUPS:
                    v = _v(res, f"comp.r3b.{w}.{t}.{m}.{g}.ratio_inc")
                    cls = "" if v is None else (" class=\"lt\"" if v < 1 else (" class=\"gt\"" if v > 1.1 else ""))
                    cells.append(f"<td{cls}>{'' if v is None else f'{v:.3f}'}</td>")
            rows.append(f"<tr><td class=\"tl\">{html.escape(NAMES_B[m])}, {w} window</td>{''.join(cells)}</tr>")
    out = [head, f"<p>{tag('MODEL')}Ratio of mean scaled absolute error to the CPB baseline's (below 1 is better).</p>",
           f"<div class=\"scroll\"><table>{hdr}{sub}{''.join(rows)}</table></div>"]
    summ = []
    for m in ms:
        a = _v(res, f"comp.r3b.expanding.summary.{m}.better_than_inc_groups")
        b = _v(res, f"comp.r3b.rolling.summary.{m}.better_than_inc_groups")
        c = _v(res, f"comp.r3b.expanding.summary.{m}.better_than_b1_groups")
        if None not in (a, b, c):
            summ.append(f"{html.escape(NAMES_B[m])} has lower error than the CPB baseline in {int(a)} of {n} groups "
                        f"(rolling window {int(b)}), and lower than the original B1 in {int(c)}")
    rej = _v(res, "comp.r3b.expanding.summary.provisional_rejections")
    if summ:
        out.append(f"<p>{tag('MODEL')}" + "; ".join(summ) + "."
                   + (f" Provisional registered tests against the CPB baseline: {int(rej)} rejection"
                      f"{'s' if int(rej) != 1 else ''} at {ALPHA * 100:g}%." if rej is not None else "") + "</p>")
    return "".join(out)


CHOICES = [
    ("Round-three targets", "Volumes and prices (deflators) instead of values; terms of trade reported", "Tatu", "approved 2026-12-15"),
    ("Round-three variants", "CPB foreign demand, terms of trade, ECB variables, long-run prior, drifting share, two lags, ragged edge", "Tatu", "approved 2026-12-15"),
    ("CPB region mapping", "BIS partners mapped to CPB regions; Poland under other advanced economies as CPB classifies it; Hong Kong, Korea, Singapore and Taiwan read as CPB's Asian advanced group", "Claude", "for your review"),
    ("New baseline", "CPB foreign demand variant becomes the incumbent for further tuning; two lags tested on top", "Tatu", "approved 2026-12-15"),
    ("C3 reproducibility", "B2's errors and C3's features rounded to 6 decimals before the boosted trees, and the validation error to 12 decimals when choosing depth and rounds (ties go to fewer rounds and depth 1). This makes split flips across machines much less likely but cannot rule them out, and it changes C3's targets slightly, not just tie-breaking. It is not in the registered settings. C3 and the combinations were rerun", "Tatu", "approved 2026-12-16"),
    ("Long-run prior rows", "Export volume minus foreign demand, import volume minus import demand, terms of trade, relative import price, competitiveness, foreign demand minus world trade; trends: world trade, import price, import demand, Finnish production", "Tatu", "approved 2026-12-15"),
]


def lede(res=None) -> str:
    res = res or _res()
    ms = [m for m in models_present(res) if m != "BENCH"]
    b = {m: _v(res, f"comp.r3.expanding.summary.{m}.better_than_b1_groups") for m in ms}
    if not b or None in b.values():
        return ""
    top = max(b.values())
    best = [m for m in ms if b[m] == top]
    return (f"</p><p class=\"lede\">{tag('MODEL')}Round three tried to improve the Bayesian VAR on volumes and prices "
            f"(see <a href=\"#round3\">Round three</a>). The best single change, "
            f"{html.escape(' and '.join(NAMES[m].lower() for m in best))}, beats the current B1 in {int(top)} of "
            f"{len(TARGETS) * len(GROUPS)} target and horizon groups (expanding window, provisional).")
