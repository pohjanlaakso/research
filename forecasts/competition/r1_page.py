#!/usr/bin/env python3
"""Build the round-one forecast report page (HTML) from computed artifacts only.

    python forecasts/competition/r1_page.py [out.html]

Reads results/results.json (comp.r1.*, H-*), forecasts/competition/expanding.csv and
expanding_final.csv, and the observed targets through datalayer (full_data). Writes one
self-contained HTML page; every number on it comes from those files. Text that is not a
number is fixed in forecasts/competition/r1_page.template.html; statements about
model output are derived from the data in prose().
"""
from __future__ import annotations

import html
import json
import sys
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from forecasting.competition.data import full_data  # noqa: E402
from forecasting.competition.evaluate import GROUPS  # noqa: E402
from forecasting.competition.models import TARGETS  # noqa: E402

OUTDIR = ROOT / "forecasts" / "competition"
TEMPLATE = Path(__file__).with_name("r1_page.template.html")
NAMES = {"FI_EXP_VOL_SA": "Exports, volume", "FI_EXP_VAL_SA": "Exports, current prices",
         "FI_IMP_VOL_SA": "Imports, volume", "FI_IMP_VAL_SA": "Imports, current prices"}
# Wording thresholds for the page's derived sentences (presentation only, no effect on results):
NARROW_COVERAGE_PCT = 70   # medium-horizon 80% bands called "too narrow" below this hit rate
CLOSE_BENCH_SHARE = 0.5    # forecast "stays close" to the benchmark when this share of members is BENCH
ALPHA = float(tomllib.loads((Path(__file__).resolve().parents[2] / "forecasting" / "competition"
                            / "settings.toml").read_text())["test"]["alpha"])  # registered level
CI_RUN2 = "48883961058"     # a later run: E1 figures mismatched too
CI_RUN2_URL = "https://github.com/pohjanlaakso/research/actions/runs/" + CI_RUN2
DEPART_PP = 0.05           # combination growth departs from the benchmark by more than this (pp)
LOW_GROWTH_PCT = 0.5       # "below 0.5% growth" split in the import-volume disagreement sentence
HIGH_GROWTH_PCT = 2.0      # "2% or more" split in the same sentence
MODELS = ["BENCH", "B1", "B2", "B3", "C3", "D1", "D2", "D3", "E1", "FINAL"]


def clean(xs):
    return [None if (x is None or (isinstance(x, float) and np.isnan(x))) else x for x in xs]


def r(res, k):
    v = res.get(k)
    if v is None or v["value"] is None or not np.isfinite(float(v["value"])):
        return None
    return float(v["value"])


def build() -> dict:
    res = json.loads((ROOT / "results" / "results.json").read_text())["results"]
    full = full_data()
    bt = pd.read_csv(OUTDIR / "expanding.csv")
    from forecasting.competition.hyptest import check_csv
    check_csv(bt)          # the CSV must be the one whose check sums are recorded
    fin = pd.read_csv(OUTDIR / "expanding_final.csv")
    T = fin["origin"].max()
    years = list(range(pd.Period(T, freq="Q").year, pd.Period(T, freq="Q").year + 4))
    out = {"origin": T, "years": years, "targets": [], "tests": [], "settings": {}}
    P = "comp.r1.expanding."
    out["summary"] = {k: r(res, f"{P}summary.{k}") for k in
                      ("groups", "final_below_bench_groups", "export_single_below", "b3_worst_groups",
                       "b3_max_ratio", "live_bench_share_pct")}
    for k in ("origins_scored", "b3_fallbacks", "horizon", "rolling_quarters", "min_past_errors",
              "interval_level"):
        out["settings"][k] = r(res, P + "settings." + k)
    out["settings"]["b3_fallbacks_rolling"] = r(res, "comp.r1.rolling.settings.b3_fallbacks")
    for tgt, col in TARGETS.items():
        hist = np.exp(full.q[col].dropna())
        hist = hist[hist.index >= pd.Period("2015Q1", freq="Q")]
        f = fin[(fin["origin"] == T) & (fin["target"] == tgt)].sort_values("step")
        for _, row in f.iterrows():          # the final CSV must be the recorded one (review F4)
            for col_csv, key in (("forecast", "point"), ("lo80", "lo80"), ("hi80", "hi80")):
                want = r(res, f"{P}{tgt}.FINAL.{row['period']}.{key}")
                if want is None:
                    raise SystemExit(f"no recorded result for {tgt} {row['period']} {key}")
                if not np.isclose(row[col_csv], want, rtol=1e-6):
                    raise SystemExit(f"expanding_final.csv differs from results for {tgt} {row['period']} {key}")
        last = bt[(bt["origin"] == T) & (bt["target"] == tgt)]
        paths = {m: np.exp(g.sort_values("step")["log_forecast"]).round(1).tolist()
                 for m, g in last.groupby("model")}
        t = {"id": tgt, "name": NAMES[tgt],
             "hist": [[str(p), round(float(v), 1)] for p, v in hist.items()],
             "periods": f["period"].tolist(),
             "point": clean(f["forecast"].round(1).tolist()),
             "lo": clean(f["lo80"].round(1).tolist()), "hi": clean(f["hi80"].round(1).tolist()),
             "members": f["members"].tolist(),
             "paths": paths,
             "last_level": r(res, f"{P}{tgt}.obs.last_level"),
             "last_yoy": r(res, f"{P}{tgt}.obs.last_yoy_pct"),
             "growth": {m: {y: r(res, f"{P}{tgt}.{m}.{y}.growth_pct") for y in years}
                        for m in MODELS},
             "ratio": {w: {m: {g: r(res, f"comp.r1.{w}.{tgt}.{m}.{g}.ratio") for g in GROUPS}
                           for m in MODELS if m != "BENCH"} for w in ("expanding", "rolling")},
             "mase_bench": {g: r(res, f"{P}{tgt}.BENCH.{g}.mase") for g in GROUPS},
             "cov80": {w: {g: r(res, f"comp.r1.{w}.{tgt}.FINAL.{g}.cov80") for g in GROUPS}
                       for w in ("expanding", "rolling")}}
        out["targets"].append(t)
    for p in sorted((ROOT / "hypotheses").glob("H-*.md")):
        hid = p.name[:6]
        if r(res, f"{hid}.p_value") is None:
            continue
        title = next(l for l in p.read_text().splitlines() if l.startswith("title"))
        out["tests"].append({"id": hid, "title": title.split("=", 1)[1].strip().strip('"'),
                             "p": r(res, f"{hid}.p_value"), "holm": r(res, f"{hid}.p_holm"),
                             "n": r(res, f"{hid}.n"), "diff": r(res, f"{hid}.mean_diff")})
    return out


def e1_shift_summary() -> str:
    """Read the E1 shift diagnostic's verdicts from its saved output (written by
    forecasts/competition/e1_shift_check.py), so the page never states a stale result."""
    f = Path(__file__).resolve().parent / "e1_shift_check.txt"
    from forecasting.competition.models import e1_code_fingerprint
    fp = [ln.split(":", 1)[1].strip() for ln in f.read_text().splitlines()
          if ln.startswith("e1 code fingerprint:")]
    if fp != [e1_code_fingerprint()]:
        raise SystemExit("e1_shift_check.txt was not produced by the current E1 code; rerun "
                         "forecasts/competition/e1_shift_check.py")
    verdicts = [ln.rsplit("|", 1)[1].strip() for ln in f.read_text().splitlines()
                if "largest forecast gap" in ln]
    if not verdicts:
        raise SystemExit("e1_shift_check.txt has no verdict lines; rerun e1_shift_check.py")
    if all(v == "passes" for v in verdicts):
        return ("A copy of the export volume and import value series shifted by a constant now gives the same fit "
                "(forecasts/competition/e1_shift_check.txt); since the fit runs on the series minus its "
                "first value, this mainly shows the centring works, not that every CPU agrees.")
    return ("A copy of a series shifted by a constant still gives a different fit "
            "(forecasts/competition/e1_shift_check.txt).")


FAILING_STATUSES = ("MISMATCH", "NOT_REPRODUCED", "UNREPRODUCIBLE")   # scripts/recompute.py FAILING


def ci_runs() -> dict[str, list[str]]:
    """Every run saved in forecasts/competition/ci_recompute_runs.md: URL -> failing row ids."""
    f = Path(__file__).resolve().parent / "ci_recompute_runs.md"
    out, url = {}, None
    for ln in f.read_text().splitlines():
        if ln.startswith("Run: "):
            url = ln.split()[1]
            out[url] = []
        elif url and ln.startswith("> | ") and ln.count("|") >= 3:
            rid, status = (c.strip() for c in ln.split("|")[1:3])
            if status in FAILING_STATUSES and not rid.startswith("notes/"):
                out[url].append(rid)
    return out


def latest_ci_run() -> tuple[str, str, dict, list[str]]:
    """The last run saved in forecasts/competition/ci_recompute_runs.md: its URL, the text
    after the URL on its Run: line (head commit, retrieval date), the count of failing E1
    rows, and the ids of all its failing rows (any status). Stops if the saved rows do not
    add up to the run's own failing count."""
    f = Path(__file__).resolve().parent / "ci_recompute_runs.md"
    url, note, rows, failing = None, "", [], None
    for ln in f.read_text().splitlines():
        if ln.startswith("Run: "):
            url, rows, failing = ln.split()[1], [], None
            note = ln.split(None, 2)[2] if len(ln.split(None, 2)) > 2 else ""
        elif ln.startswith("> ") and " result(s), " in ln and " failing" in ln:
            try:
                failing = int(ln.split(" result(s), ")[1].split(" failing")[0])
            except ValueError:
                raise SystemExit(f"ci_recompute_runs.md: cannot read the failing count in {ln!r}")
        elif ln.startswith("> | ") and ln.count("|") >= 3:
            rid, status = (c.strip() for c in ln.split("|")[1:3])
            if status in FAILING_STATUSES and not rid.startswith("notes/"):
                rows.append(rid)
    if url is None:
        raise SystemExit("ci_recompute_runs.md lists no run")
    if failing is None or failing != len(rows):
        raise SystemExit(f"ci_recompute_runs.md: the last run's summary says {failing} failing but "
                         f"{len(rows)} failing rows are saved; save every failing row")
    n = {"E1": sum(".E1." in r for r in rows)}
    return url, note, n, rows


def describe_mismatches(rows: list[str]) -> str:
    """Plain-language list of what a saved CI run's MISMATCH rows cover: the models whose
    figures differ (ids comp.r1.<window>.<target>.<model>.*), the named settings and
    summary values, and any other result ids verbatim. Empty rows give an empty string."""
    models, named, other = [], [], []
    for r in rows:
        parts = r.split(".")
        if r.startswith("comp.r1.") and len(parts) > 4 and parts[3] in ("settings", "summary"):
            key = parts[4]
            if key not in named:
                named.append(key)
        elif r.startswith("comp.r1.") and len(parts) > 4 and parts[4] in MODELS:
            if parts[4] not in models:
                models.append(parts[4])
        elif r not in other:
            other.append(r)
    names = ["the combination" if m == "FINAL" else m for m in MODELS if m in models]
    bits = []
    if names:
        bits.append("figures of " + ", ".join(names))
    if named:
        bits.append("the recorded values " + ", ".join(f"<code>{html.escape(c)}</code>" for c in named))
    if other:
        bits.append("the results " + ", ".join(f"<code>{html.escape(c)}</code>" for c in other))
    return " and ".join(bits)


LIBS = ("numpy", "pandas", "scipy", "scikit-learn", "statsmodels")


def library_pin_text() -> str:
    """The recorded CSVs' library versions must equal requirements.txt's pins, and their Python
    the minor version CI installs (.github/workflows/checks.yml); otherwise stop (review 39, F3)."""
    import re
    pins = dict(re.findall(r"^([A-Za-z0-9_.-]+)==(\S+)", (ROOT / "requirements.txt").read_text(), re.M))
    ci_py = re.search(r'python-version:\s*"([0-9.]+)"',
                      (ROOT / ".github" / "workflows" / "checks.yml").read_text()).group(1)
    for window in ("expanding", "rolling"):
        libs = tomllib.loads((OUTDIR / f"{window}.meta.toml").read_text()).get("libraries")
        if not libs:
            raise SystemExit(f"{window}.meta.toml records no library versions: rerun the backtest")
        bad = {k: (libs.get(k), pins.get(k)) for k in LIBS if libs.get(k) != pins.get(k)}
        if bad:
            raise SystemExit(f"{window}.csv was computed with other versions than requirements.txt pins: {bad}")
        if ".".join(libs["python"].split(".")[:2]) != ci_py:
            raise SystemExit(f"{window}.csv was computed with Python {libs['python']}, CI uses {ci_py}")
    return f"Python {ci_py}, " + ", ".join(f"{k} {pins[k]}" for k in LIBS)


def tag(k):
    return f'<span class="tag">{k}</span>'


def prose(d: dict) -> dict:
    """Text blocks; every number in them is formatted from the data built above."""
    ci_url, ci_note, ci_n, ci_rows = latest_ci_run()
    ci_desc = describe_mismatches(ci_rows)
    ci_note = (" " + html.escape(ci_note)) if ci_note else ""
    ci_id = html.escape(ci_url.rstrip("/").rsplit("/", 1)[1])
    ci_url = html.escape(ci_url, quote=True)
    if not any(".E1." in r for r in ci_runs().get(CI_RUN2_URL, [])):
        raise SystemExit(f"the page says CI run {CI_RUN2} reported E1 mismatches, but "
                         "ci_recompute_runs.md does not list any for it")
    if ci_n["E1"] == 0:
        e1_ci_text = (f"On the latest saved run (<a href=\"{ci_url}\">CI run {ci_id}</a>) the recompute "
                      "check lists no E1 figure as a mismatch.")
    else:
        e1_ci_text = (f"The latest saved run (<a href=\"{ci_url}\">CI run {ci_id}</a>) still lists E1 "
                      "figures as mismatches.")
    t = {x["id"]: x for x in d["targets"]}
    g = lambda tg, m, y: t[tg]["growth"][m][y]  # noqa: E731
    rat = lambda tg, m, grp, w="expanding": t[tg]["ratio"][w][m][grp]  # noqa: E731
    fin_below = [(x["name"], grp) for x in d["targets"] for grp in GROUPS
                 if rat(x["id"], "FINAL", grp) is not None and rat(x["id"], "FINAL", grp) < 1]
    rej = [h for h in d["tests"] if h["holm"] is not None and h["holm"] < ALPHA]
    st = d["settings"]
    imv = t["FI_IMP_VOL_SA"]
    mem = imv["members"]
    p = {}
    Y = d["years"]
    exp_ids = ["FI_EXP_VOL_SA", "FI_EXP_VAL_SA"]
    exp_single_below = [(x, m, grp) for x in exp_ids for m in MODELS if m not in ("BENCH", "FINAL")
                        for grp in GROUPS if (rat(x, m, grp) or 9) < 1]
    expvol_is_bench = all(m == "BENCH" for m in t["FI_EXP_VOL_SA"]["members"])
    imp_dep = next((y for y in Y[1:] if g("FI_IMP_VOL_SA", "FINAL", y) is not None and g("FI_IMP_VOL_SA", "BENCH", y) is not None and abs(g("FI_IMP_VOL_SA", "FINAL", y) - g("FI_IMP_VOL_SA", "BENCH", y)) > DEPART_PP), None)
    b3b2 = [h for h in d["tests"] if "B3 vs B2" in h["title"]]
    b3b2_min = min(h["p"] for h in b3b2) if b3b2 else None
    allmem = [m for x in d["targets"] for m in x["members"]]
    bench_share = sum(m == "BENCH" for m in allmem) / len(allmem)
    cov_med = {x["id"]: x["cov80"]["expanding"]["medium"] for x in d["targets"]}
    narrow = all(v is not None and v < NARROW_COVERAGE_PCT for v in cov_med.values())
    b3_max = max(rat(x["id"], "B3", grp) or 0 for x in d["targets"] for grp in GROUPS)
    b3_worst = sum(max((m for m in MODELS if m not in ("BENCH", "FINAL")),
                       key=lambda m: rat(x["id"], m, grp) or 0) == "B3"
                   for x in d["targets"] for grp in GROUPS)
    n_groups = len(d["targets"]) * len(GROUPS)
    # every count the prose prints is a recorded result; the page's own derivation must agree
    sm = d["summary"]
    for k, mine in (("groups", n_groups), ("final_below_bench_groups", len(fin_below)),
                    ("export_single_below", len(exp_single_below)), ("b3_worst_groups", b3_worst),
                    ("b3_max_ratio", b3_max), ("live_bench_share_pct", 100 * bench_share)):
        if sm[k] is None or not np.isclose(sm[k], mine, rtol=1e-9):
            raise SystemExit(f"r1_page: summary.{k} recorded {sm[k]} but the page derives {mine}")
    b3b2_rej = any(h["holm"] is not None and h["holm"] < ALPHA for h in b3b2)
    b3b2_done = bool(b3b2) and all(h["holm"] is not None for h in b3b2)   # every decision statistic present

    def runs(ms):
        out, k = [], 0
        while k < len(ms):
            j = k
            while j + 1 < len(ms) and ms[j + 1] == ms[k]:
                j += 1
            who = "the benchmark" if ms[k] == "BENCH" else ms[k].replace("+", ", ")
            out.append(f"{who} {k + 1} to {j + 1} quarters ahead" if j > k else f"{who} {k + 1} quarter{'' if k == 0 else 's'} ahead")
            k = j + 1
        return "; ".join(out)

    close = "so the forecast stays close to it" if bench_share >= CLOSE_BENCH_SHARE else "but the forecast departs from it"
    if not exp_single_below:
        p["HEADLINE"] = f"{tag('INTERP')}No model beats the simple benchmark for exports yet, {close}"
    else:
        p["HEADLINE"] = f"{tag('INTERP')}Few models beat the simple benchmark, {close}"
    lede = [f"{tag('MODEL')}Round one of the model competition ran {len(MODELS) - 1} models on "
            f"{st['origins_scored']:.0f} past forecast origins. "]
    lede.append("No single model has smaller errors than the univariate benchmark for exports. "
                if not exp_single_below else
                (f"For exports, a single model beats the benchmark in only {len(exp_single_below)} model and horizon "
                 f"group cases, and by at most {100 * (1 - min(rat(*c) for c in exp_single_below)):.0f}%. "
                 if len(exp_single_below) > 1 else
                 f"Only one single model beats the benchmark for exports, in one horizon group: "
                 f"{exp_single_below[0][1]} for {NAMES[exp_single_below[0][0]].lower()}, {exp_single_below[0][2]} "
                 f"(ratio {rat(*exp_single_below[0]):.4f}). "))
    lede.append(f"The combination beats the benchmark in {len(fin_below)} of {n_groups} target and horizon groups, "
                f"and {100 * bench_share:.0f}% of its live quarterly forecasts are the benchmark alone. ")
    if expvol_is_bench and all(g('FI_EXP_VOL_SA', 'FINAL', y) is not None for y in Y[1:3]):
        lede.append(f"The export volume forecast is the benchmark: growth of {g('FI_EXP_VOL_SA','FINAL',Y[1]):.1f}% "
                    f"in {Y[1]} and {g('FI_EXP_VOL_SA','FINAL',Y[2]):.1f}% in {Y[2]}. ")
    if imp_dep:
        lede.append(f"For import volume the combination leaves the benchmark in {imp_dep}: growth of "
                    f"{g('FI_IMP_VOL_SA','FINAL',imp_dep):.1f}% against the benchmark's "
                    f"{g('FI_IMP_VOL_SA','BENCH',imp_dep):.1f}%. ")
    if narrow:
        lede.append("At medium horizons the 80% intervals held the outcome in "
                    + ", ".join(f"{v:.0f}%" for v in cov_med.values()) + " of past cases (by target). ")
    interp = []
    if narrow:
        interp.append("The intervals are too narrow")
    if imp_dep:
        interp.append("the import path mixes models from one horizon to the next")
    if interp:
        lede.append(f"</p><p class=\"lede\">{tag('INTERP')}" + ", and ".join(interp)
                    + (", so read the later import years as model disagreement rather than a turn in the cycle."
                       if imp_dep else "."))
    p["LEDE"] = "".join(lede)
    p["FORECAST_NOTES"] = (
        f"<h3>Reading the charts</h3><p>{tag('MODEL')}Members of the combination for import volume, by "
        f"horizon: {runs(mem)}. For imports at current prices: {runs(t['FI_IMP_VAL_SA']['members'])}. "
        "The member set is chosen per horizon from past errors.</p>"
        + (f"<p>{tag('INTERP')}Where the members change, the line bends: each quarter ahead is a separate "
           "forecast, not one coherent scenario.</p>" if len(set(mem)) > 1 else "")
        + (f"<p>{tag('INTERP')}The bands come from the combination's own past errors and held the outcome "
           "less often than 80% of the time at medium horizons, so the true uncertainty two to three years "
           "out is larger than drawn.</p>" if narrow else ""))
    # review round 7, F3: only complete forecast years have growth records
    Yg = [y for y in Y[1:] if all(g("FI_IMP_VOL_SA", m, y) is not None for m in MODELS)]
    if not Yg:
        raise SystemExit("no forecast year has an import-volume growth record for every model")
    single_models = [m for m in MODELS if m not in ("BENCH", "FINAL")]   # review 20, F1
    yd = max(Yg, key=lambda y: np.ptp([g("FI_IMP_VOL_SA", m, y) for m in single_models]))
    shown = {m: round(g("FI_IMP_VOL_SA", m, yd), 1) for m in single_models}   # as printed (review 21, F3)
    low = [m for m in single_models if shown[m] < LOW_GROWTH_PCT]
    high = [m for m in single_models if shown[m] >= HIGH_GROWTH_PCT]
    lo_m = min(single_models, key=lambda m: g("FI_IMP_VOL_SA", m, yd))
    hi_m = max(single_models, key=lambda m: g("FI_IMP_VOL_SA", m, yd))
    p["GROWTH_NOTES"] = (
        f"<p>{tag('MODEL')}The single models disagree most about import volume in {yd}: growth ranges from "
        f"{g('FI_IMP_VOL_SA', lo_m, yd):.1f}% ({lo_m}) to {g('FI_IMP_VOL_SA', hi_m, yd):.1f}% ({hi_m})"
        + (f"; below {LOW_GROWTH_PCT:g}% for {', '.join(low)}" if low else "")
        + (f"; {HIGH_GROWTH_PCT:g}% or more for {', '.join(high)}" if high and low else "") + ".</p>"
        + (f"<p>{tag('INTERP')}The backtest does not yet say which side to trust that far out.</p>"
           if low and high else ""))
    single = "; ".join(f"{m} for {x['name'].lower()}, {grp} ({rat(x['id'], m, grp):.2f})"
                       for x in d["targets"] for grp in GROUPS for m in MODELS
                       if m not in ("BENCH", "FINAL") and rat(x["id"], m, grp) is not None
                       and rat(x["id"], m, grp) < 1) or "none"
    below = "; ".join(f"{n.lower()}, {grp}" for n, grp in fin_below) or "none"
    p["ACCURACY_NOTES"] = (
        f"<p>{tag('MODEL')}In the expanding window the combination has a smaller error than the benchmark "
        f"in {len(fin_below)} of {n_groups} target and horizon groups ({below}). B3, the threshold error-correction "
        f"model, has the largest error ratio in {b3_worst} of {n_groups} groups, up to {b3_max:.2f} times the "
        "benchmark's.</p>"
        f"<p>{tag('MODEL')}Single models with a smaller error than the benchmark in a group of the expanding "
        f"window: {single}.</p>"
        f"<p>{tag('INTERP')}" + ("Those are the leads to follow in round two." if single != "none"
                                 else "No single model is a clear lead for round two.")
        + (" The intervals are the weakest part and are the first thing to fix." if narrow else "") + "</p>")
    rj = "; ".join(f"{h['id']} ({h['title']}, Holm p {h['holm']:.3f})" for h in rej)
    p["TEST_NOTES"] = (
        f"<p>{tag('MODEL')}{len(rej)} of {len(d['tests'])} tests reject" + (f": {rj}." if rej else ".")
        + (f" The smallest unadjusted p-value of B3 against B2 is {b3b2_min:.3f}." if b3b2_min is not None else "") + "</p>"
        + (f"<p>{tag('INTERP')}The threshold version shows no significant gain over the linear error-correction model."
           + (" B3 has the largest errors in most groups, so a win against it says little." if b3_worst > n_groups / 2
              and any("vs B3" in h["title"] for h in rej) else "") + "</p>" if b3b2_done and not b3b2_rej else ""))
    p["METHOD"] = (
        "<h2>How it was made</h2>"
        f"<p>{tag('MODEL')}Targets: Statistics Finland's quarterly national accounts, exports and imports of "
        "goods and services, in volume and at current prices, seasonally and working-day adjusted as "
        "published (series FI_QNA_EXP_Q and FI_QNA_IMP_Q, pinned vintages in the repository).</p>"
        f"<p>{tag('MODEL')}Competitors: the univariate benchmark ensemble; B1 Bayesian VAR in log levels "
        "(Minnesota, sum-of-coefficients and single-unit-root priors, pandemic variance scaling, "
        "hyperparameters by marginal likelihood); B2 error-correction equations; B3 threshold "
        "error correction; C3, B2 plus gradient boosting on B2's known errors; D1, D2, D3, principal "
        "components, ridge and lasso on the indicator panel; E1, unobserved components (trend, damped "
        "cycle, irregular) with the Kalman filter.</p>"
        f"<p>{tag('MODEL')}Backtest: every model is re-estimated at each quarterly origin on data published "
        f"by that origin's cut-off only, {st['horizon']:.0f} quarters ahead. Expanding window is the headline; "
        f"a rolling window of {st['rolling_quarters']:.0f} quarters is the robustness check, with every "
        "scaling, seasonal adjustment and error scale fitted on the window only. Tests replace all data "
        "after the cut-off with random numbers and require identical forecasts.</p>"
        f"<p>{tag('MODEL')}Combination: at each origin and horizon, the models whose past errors there "
        f"(at least {st['min_past_errors']:.0f} published outcomes) are below the benchmark's, averaged with "
        "equal weights; the benchmark if none is. Until a horizon has that many published outcomes, all "
        "candidate models except the benchmark are averaged.</p>")
    p["REVIEW"] = (
        "<h2>For Tatu's review</h2>"
        f"<p>{tag('INTERP')}Amendments recorded in the settings and in every hypothesis file:</p><ul>"
        "<li>Import drivers (import-weighted demand, relative import price) added to B1, so the import "
        "equations use B1's posterior draws (your choice).</li>"
        "<li>Customs values seasonally adjusted with robust STL at every origin, on that origin's window "
        "(your choice).</li>"
        "<li>E1, unobserved components, added as a standard competitor and candidate member (your approval).</li>"
        "<li>E1 chooses its cycle period and damping on a fixed grid by profile likelihood, the variances still "
        "by maximum likelihood (your approval on 14 December, made after the first results). The earlier free "
        f"search reached different optima on different CPUs (<a href=\"{CI_RUN2_URL}\">CI run {CI_RUN2}</a> "
        f"reported E1 mismatches). {e1_ci_text}</li>"
        "<li><b>Not yet seen by you:</b> the interval method. The registered linear pool needs a "
        "predictive density from every member, and only B1 has one, so the 80% interval is the 10th to "
        "90th percentile of the combination's own past errors at each horizon.</li></ul>"
        f"<p>{tag('INTERP')}Still open: the linter question (let it prefer the results a note declares). "
        "Until it is settled the citation-support check flags numbers that match an older result first.</p>"
        "<p>Points from the code reviews:</p><ul>"
        + (f"<li>{tag('OBS')}Recompute on GitHub (<a href=\"{ci_url}\">CI run {ci_id}</a>, the latest saved run"
           f"{ci_note}, saved in forecasts/competition/ci_recompute_runs.md): {ci_desc} failed the CI recompute "
           "check against the values committed at that head. "
           f"{tag('OBS')}Rerun here with GitHub's library versions, the backtest gives GitHub's values "
           "(forecasts/competition/library_version_check.md). "
           f"{tag('OBS')}Every figure on this page was computed with the versions pinned in requirements.txt "
           f"({html.escape(library_pin_text())}; checked against the backtest files when this page was built). "
           f"{tag('MODEL')}Model figures must recompute to four decimals (your decision).</li>"
           if ci_desc else
           f"<li>{tag('OBS')}Recompute on GitHub (<a href=\"{ci_url}\">CI run {ci_id}</a>, the latest saved run"
           f"{ci_note}): no figure failed the recompute check.</li>") +
        f"<li>{tag('MODEL')}Rolling window: C3 learns from B2's past errors, and those B2 fits used their own "
        "windows, which reach back before the current window's start. No future data enters; the expanding "
        "headline is unaffected.</li>"
        f"<li>{tag('MODEL')}The test uses Newey-West (Bartlett) weights with the Harvey-Leybourne-Newbold "
        f"correction, as registered. {tag('INTERP')}Whether that correction keeps its small-sample size with "
        "Bartlett weights has not been checked here; a simulation or the original paper would settle it.</li>"
        f"<li>{tag('MODEL')}The test sample stops at the registered last origin, but outcomes published later "
        f"still add groups for earlier origins. {tag('INTERP')}Freezing the outcome vintage too would fix the "
        "sample exactly.</li>"
        f"<li>{tag('INTERP')}The monthly cut-off may be one month stricter than the settings' wording. "
        "That is conservative, never a leak.</li></ul>")
    p["CAVEATS"] = (
        "<h2>Caveats</h2><ul>"
        "<li>Round one's models use monthly indicators only as complete quarters; of round two's models, "
        "F1-F3 and the factor model use the months published by each cut-off (the ragged edge).</li>"
        "<li>Only one data vintage is pinned, so later revisions leak into the backtest history "
        "for every model alike.</li>"
        "<li>Import contents are direct shares from the use tables, not total import contents.</li>"
        "<li>Not built yet: bridge equations (A1), the boosted variant of the three-step chain (A3 LGB+) "
        "and round one's B1 variants (Student-t, outlier volatility, growth); round three's B1 variants are "
        "under <a href=\"#round3\">Round three</a>.</li></ul>")
    p["NEXT"] = (
        "<h2>Next</h2><ul>"
        "<li>Round two's formal tests, once its registration is merged; your decisions on the choices "
        "marked for review below.</li>"
        "<li>Monthly indicators for those models are registered for your review but not yet fetched or "
        "pinned: new manufacturing orders, export turnover of industry, industrial output, sea freight and "
        "container traffic (Statistics Finland), and the EU industry survey with export order books and "
        "non-domestic turnover (Eurostat), leading indicators for the main partners (OECD), and world "
        "commodity prices with Brent oil (IMF).</li>"
        "<li>Better intervals: a density for every member so the registered linear pool can run.</li>"
        "<li>A model for domestic demand, so the import equations get better drivers.</li></ul>")
    p["FOOTER"] = (f"Origin {d['origin']}. Growth rates, error ratios, coverage and test results are recorded "
                   "results (results/results.json). The chart lines and the quarterly table are read from "
                   "forecasts/competition/expanding.csv and expanding_final.csv, written by "
                   "forecasts/competition/r1_expanding.py; the backtest file is checked against its recorded check sums "
                   "and every combination row against its recorded result; the "
                   "published history comes from the pinned series through datalayer.load. Built by "
                   "forecasts/competition/r1_page.py. Labels: OBS published data, MODEL model output, "
                   "INTERP interpretation.")
    return p


def main() -> None:
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else OUTDIR / "r1_report.html"
    data = build()
    html = TEMPLATE.read_text().replace("/*DATA*/null", json.dumps(data, allow_nan=False)
                                        .replace("</", "<\\/"))
    from forecasts.competition.r2_sections import choices, lede, round2
    from forecasts.competition import r2_sections, r3_sections
    r2_sections.CHOICES = [*r2_sections.CHOICES, *[c for c in r3_sections.CHOICES if c not in r2_sections.CHOICES]]
    blocks = {**prose(data), "ROUND2": round2(), "ROUND3": r3_sections.round3(), "CHOICES": choices()}
    blocks["LEDE"] = blocks["LEDE"] + r3_sections.lede() + lede()
    for k, v in blocks.items():
        assert f"__{k}__" in html, k
        html = html.replace(f"__{k}__", v)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if "{tag(" in html or "{st[" in html or "{CI_RUN" in html:   # review 27: an f-string prefix was missing
        raise SystemExit("unrendered placeholder in the page text: a string literal lacks its f prefix")
    dest.write_text(html)
    print(f"wrote {dest}")


if __name__ == "__main__":
    main()
