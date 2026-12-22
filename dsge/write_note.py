#!/usr/bin/env python3
"""Write notes/2026-12-21-trade-dsge.md from results/results.json (dsge.* results), so
every number in the note is the recorded value rounded for display.

    python dsge/write_note.py
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = json.loads((ROOT / "results" / "results.json").read_text())["results"]
NOTE = ROOT / "notes" / "2026-12-21-trade-dsge.md"


def v(rid: str) -> float:
    return RES[f"dsge.{rid}"]["value"]


def f(rid: str, d: int = 2) -> str:
    x = round(v(rid), d)
    return f"{x:.{d}f}" if d else f"{int(round(x))}"


def band(prefix: str, d: int = 2) -> str:
    return f"{f(prefix + '.median', d)} ({f(prefix + '.q10', d)} to {f(prefix + '.q90', d)})"


TRADE = [("eta_x", "export price elasticity"), ("rho_x", "export adjustment (lag weight)"),
         ("omega", "weight of own cost in the export price target"),
         ("phi_x", "short-run pass-through, export price"), ("phi_m", "short-run pass-through, import price"),
         ("kappa_x", "error correction, export price"), ("kappa_m", "error correction, import price"),
         ("theta_e", "energy weight in import costs"), ("sigma_m", "import substitution elasticity"),
         ("rho_zx", "market-share shock persistence"), ("rho_zm", "import-preference shock persistence")]
VARS = [("x", "export volume"), ("m", "import volume"), ("px", "export price"), ("pm", "import price"),
        ("tot", "terms of trade"), ("y", "GDP volume"), ("nx", "net exports, % of GDP")]
HOR = [("next_quarter", "next quarter"), ("first_year", "quarters 1-4"), ("second_year", "quarters 5-8"),
       ("end", "last quarter"), ("cumulative", "sum, all quarters")]
SCEN = [("fdem_minus1", "Foreign demand 1% lower, permanently"),
        ("energy_plus20", "Energy price (USD) 20% higher for four quarters"),
        ("euro_plus5", "Euro 5% stronger against the dollar, permanently"),
        ("foreign_prices_plus5", "Competitors' and suppliers' export prices (USD) 5% higher, permanently"),
        ("ecb_plus100bp", "ECB rate one percentage point higher for eight quarters"),
        ("wages_plus1", "Wages 1% higher on impact (one-off wage shock)"),
        ("energy_plus20_typical", "Energy price 20% higher for four quarters, other foreign variables moving as they typically do"),
        ("euro_plus5_typical", "Euro 5% stronger, other foreign variables moving as they typically do")]


def scen_table(name: str) -> str:
    rows = ["| Variable | " + " | ".join(h for _, h in HOR) + " | quarters 1-4, 10th to 90th pct |",
            "| --- |" + " ---: |" * (len(HOR) + 1)]
    for var, lab in VARS:
        cells = [f(f"scen.{name}.{var}.{h}.median") for h, _ in HOR]
        b = f"{f(f'scen.{name}.{var}.first_year.q10')} to {f(f'scen.{name}.{var}.first_year.q90')}"
        rows.append(f"| {lab} | " + " | ".join(cells) + f" | {b} |")
    return "\n".join(rows)


def main() -> None:
    out = []
    w = out.append
    w("---")
    w("title: Trade DSGE for Finland - long-run check of the BVAR baseline and trade scenarios")
    w("question: How close is the BVAR baseline to a structural long-run equilibrium, and how much do foreign demand, energy prices, the euro, competitors' prices, the ECB rate and wages move Finland's exports, imports and their prices?")
    w("author: Claude (claude-opus-5-5)")
    w("created: 2026-12-21")
    w("status: draft")
    w("series: [FI_QNA_EXP_Q, FI_QNA_IMP_Q, FI_QNA_DEMAND_Q, WORLD_CPB_WTM_M, EA_EUROSTAT_EURUSD_M, RATES_EUROSTAT_3M_Q, FI_EUROSTAT_NAQ_GDP_Q, FI_EUROSTAT_NAQ_EMP_Q, FI_NAIO_USE_BP_IMP_A, FI_NAIO_USE_BP_TOTAL_A, BIS_EER_WEIGHTS_BROAD]")
    w("results: [dsge.*]")
    w("---")
    w("")
    w("# Trade DSGE for Finland: long-run check of the BVAR baseline and trade scenarios")
    w("")
    w("## Question")
    w("")
    w("How close is the BVAR baseline (`B1-CPB-L2`, origin `2026Q3`) to a structural long-run "
      "equilibrium, and how much do changes in foreign demand, energy prices, the euro, competitors' "
      "prices, the ECB rate and wages move exports, imports and their prices next quarter, in the "
      "first and second year and at the end of the forecast horizon?")
    w("")
    w("## What was built")
    w("")
    w(f"- [MODEL] A two-sector small open economy model of Finland in the euro area with imported "
      f"intermediates, written out in `dsge/README.md`. It has {f('settings.n_vars', 0)} variables, "
      f"{f('settings.n_shocks', 0)} shocks and {f('settings.n_obs', 0)} observed series; "
      f"{f('settings.n_estimated', 0)} parameters are estimated, of which {f('settings.n_trade_params', 0)} "
      f"belong to the trade block. Exports, imports, export prices and import prices have their own "
      f"equations; GDP is the expenditure identity.")
    w(f"- [MODEL] Foreign variables (CPB foreign demand with BIS weights, competitors' and foreign export "
      f"prices, energy, the euro-dollar rate, the ECB rate) form an exogenous block of AR(1) processes "
      f"with correlated innovations. Import intensities come from the Eurostat use table for imports of "
      f"{f('settings.io_year', 0)}, the latest year the data layer's publication-lag rule allows at the origin.")
    w(f"- [MODEL] Bayesian estimation on quarterly data from `2000Q1` to `2026Q3`; "
      f"{f('settings.draws_kept', 0)} posterior draws kept (acceptance rate {f('settings.acceptance', 2)}); "
      f"bands use {f('settings.draws_used', 0)} of them (the implausibility-index band every fourth of these). Forecast horizon {f('settings.horizon', 0)} quarters "
      f"(`2026Q4` to `2029Q4`), as the BVAR. Code: `dsge/`; tests: `tests/test_dsge.py`.")
    w("")
    w("## Trade-block estimates")
    w("")
    w("[MODEL] Posterior median with the 10th to 90th percentile; prior mean for comparison.")
    w("")
    w("| Parameter | Meaning | Prior mean | Posterior median (10th to 90th) |")
    w("| --- | --- | ---: | --- |")
    for n, lab in TRADE:
        w(f"| `{n}` | {lab} | {f(f'param.{n}.prior_mean')} | {band(f'param.{n}')} |")
    w("")
    w("## How much of trade is driven from abroad")
    w("")
    w(f"[MODEL] Share of the {f('settings.horizon', 0)}-quarter forecast-error variance due to the six foreign "
      "shocks, percent, posterior median (10th to 90th percentile).")
    w("")
    w("| Variable | Foreign share |")
    w("| --- | --- |")
    for var, lab in [("x", "export volume"), ("m", "import volume"), ("px", "export price"),
                     ("pm", "import price"), ("y", "GDP volume")]:
        w(f"| {lab} | {band(f'fevd.{var}.foreign', 1)} |")
    w("")
    w("## Cross-check against the BVAR baseline")
    w("")
    w("### Paths to the horizon end")
    w("")
    w("[MODEL] Cumulative change from `2026Q3` to `2029Q4`, log points x 100: BVAR median and the DSGE's own "
      "unconditional mean forecast.")
    w("")
    w("| Variable | BVAR | DSGE | BVAR minus DSGE |")
    w("| --- | ---: | ---: | ---: |")
    for var, lab in VARS[:4]:
        w(f"| {lab} | {f(f'cross.uncond.{var}.bvar', 1)} | {f(f'cross.uncond.{var}.dsge', 1)} | {f(f'cross.uncond.{var}.gap', 1)} |")
    w("")
    w("### Shocks the DSGE needs to reproduce the BVAR baseline")
    w("")
    w("[MODEL] Standardised smoothed shocks over the BVAR horizon when only the four BVAR paths are "
      "imposed, in standard deviations of each shock. For comparison, the same statistic for the "
      "smoothed in-sample shocks with only these four series observed (like for like) and with all "
      "series observed.")
    w("")
    w("| Shock | Mean over the horizon | Root mean square | In sample, four series observed | In sample, all observed |")
    w("| --- | ---: | ---: | ---: | ---: |")
    for s, lab in [("e_x", "export market share"), ("e_m", "import preference"),
                   ("e_px", "export price"), ("e_pm", "import price")]:
        w(f"| {lab} | {f(f'cross.implied.{s}.mean')} | {f(f'cross.implied.{s}.rms')} | {f(f'cross.implied.{s}.hist4_rms')} | {f(f'cross.implied.{s}.hist_rms')} |")
    w("")
    w(f"[MODEL] Implausibility index (mean squared standardised shock, all shocks): {f('cross.implausibility', 3)} "
      f"over the BVAR horizon at the posterior mode, {band('cross.implausibility', 3)} over posterior draws, "
      f"against {f('cross.implausibility_hist4', 4)} for the smoothed in-sample shocks with only the four series "
      f"observed (ratio {f('cross.implausibility_ratio', 3)}) and {f('cross.implausibility_hist', 3)} with all series observed.")
    w("")
    w("### Distance from the long-run targets")
    w("")
    w("[MODEL] Gap between each trade variable and its error-correction target, percent (log points x 100), "
      "with the model conditioned on the BVAR path.")
    w("")
    w("| Variable | At the origin | At the horizon end | In-sample standard deviation | In-sample quarters with a smaller gap (%) |")
    w("| --- | ---: | ---: | ---: | ---: |")
    for var, lab in [("x", "export volume"), ("m", "import volume"), ("px", "export price"), ("pm", "import price")]:
        w(f"| {lab} | {f(f'cross.gap.{var}.now')} | {f(f'cross.gap.{var}.end')} | {f(f'cross.gap.{var}.hist_sd')} | {f(f'cross.gap.{var}.end_pctile', 0)} |")
    w("")
    w("## Scenarios")
    w("")
    w("[MODEL] Deviation from the baseline, percent (net exports in percentage points of GDP), posterior "
      "median; last column the band for the average of quarters 1-4. The sum column adds the quarterly "
      "deviations. Foreign scenarios keep the other foreign variables at baseline, except the two "
      "\"typical\" scenarios, where they move as they typically do with the named one.")
    for name, title in SCEN:
        w("")
        w(f"### {title}")
        w("")
        w("[MODEL]")
        w("")
        w(scen_table(name))
    w("")
    w(fill((ROOT / "dsge" / "note_text.md").read_text(encoding="utf-8")).strip())
    w("")
    w("## Data gaps")
    w("")
    w("- [INTERP] Employment and hours are not modelled; wages are compensation per employee.")
    w("- [INTERP] No quarterly series for competitors' unit labour costs or partner prices by industry; the competitor "
      "price is the CPB export price index weighted as the BVAR's foreign demand.")
    w(f"- [MODEL] Import intensities are those of one input-output year ({f('settings.io_year', 0)}), the latest the publication-lag rule allows at the origin.")
    w("- [MODEL] The pandemic quarters `2020Q2` to `2020Q4` are treated as missing for the domestic series.")
    w("")
    w("## Sources")
    w("")
    w("Evidence quotes: `notes/evidence/dsge-trade-model.md`. Literature search and screening log: "
      "`dsge/literature/`.")
    # the linter reads a table and the label line right above it as one block
    out = [ln for i, ln in enumerate(out)
           if not (ln == "" and 0 < i < len(out) - 1 and out[i - 1].startswith("[MODEL]")
                   and out[i + 1].startswith("|"))]
    NOTE.write_text("\n".join(out) + "\n", encoding="utf-8")


def fill(text: str) -> str:
    """Replace {{result.id:decimals}} with the recorded value of dsge.<result.id>."""
    import re
    return re.sub(r"\{\{([\w.]+):(\d)\}\}", lambda m: f(m.group(1), int(m.group(2))), text)

if __name__ == "__main__":
    main()
