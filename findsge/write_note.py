#!/usr/bin/env python3
"""Write notes/2026-12-22-finland-dsge.md from findsge/note.md.in. Each {{id:decimals}}
becomes the recorded result findsge.<id>, rounded, and each @TABLE@ is built from such
ids, so the note cannot drift from results.json.

    python findsge/write_note.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTE = ROOT / "notes" / "2026-12-22-finland-dsge.md"
PARAMS = [("h", "consumption habit"), ("s_r", "share of hand-to-mouth households"),
          ("S", "investment adjustment cost"), ("xi_p", "domestic price stickiness"),
          ("xi_w", "wage stickiness"), ("eta_x", "export price elasticity, long run"),
          ("rho_qx", "inertia of foreign buyers' response"), ("xi_x", "export price stickiness"),
          ("phi_x", "share of exports priced at world prices"), ("sigma_m", "import substitution elasticity, long run"),
          ("rho_qm", "inertia of Finnish buyers' response"), ("xi_m", "import price stickiness"),
          ("phi_m", "share of imports priced at world prices"), ("xi_r", "retail stickiness of imported goods"),
          ("theta_e", "energy share of import prices"), ("rho_e", "inertia of consumer fuel prices")]
SENS = [("baseline", "As estimated"), ("eta_x_low", "Export price elasticity low"), ("eta_x_high", "Export price elasticity high"),
        ("sigma_m_low", "Import elasticity low"), ("sigma_m_high", "Import elasticity high"),
        ("phi_n_low", "Labour supply: inverse elasticity low"), ("phi_n_high", "Labour supply: inverse elasticity high"),
        ("real_rigidity", "Real rigidity in prices and wages")]
SENS_COLS = [("loglik", 1), ("duration_p", 0), ("duration_w", 0), ("demand_minus1.y.third_year", 2), ("euro_minus10.x.first_year", 2),
             ("euro_minus10.m.first_year", 2), ("euro_minus10.pc.after_four_quarters", 2)]
SCEN = [("demand_minus1", "World demand 1 percent lower, lasting"), ("euro_minus10", "Euro 10 percent weaker, lasting"),
        ("ecb_plus100bp", "ECB rate one point higher"), ("energy_plus20", "Energy price 20 percent higher"),
        ("export_share_minus5", "Export market share 5 percent lower at first, fading"),
        ("government_plus1gdp", "Government consumption up 1 percent of GDP at first, fading")]
VARS = [("x", "Export volume"), ("m", "Import volume"), ("px", "Export price"), ("pm", "Import price")]
GROUPS = [("nowcast", "1 to 2"), ("short", "3 to 5"), ("medium", "6 to 13")]


def band(rid: str, d: int = 2) -> str:
    return f"{{{{{rid}.median:{d}}}}} ({{{{{rid}.q10:{d}}}}} to {{{{{rid}.q90:{d}}}}})"


def tables() -> dict:
    sc = "scen.{}.{}.{}"
    return {
        "PARAMS": [f"| {lab} (`{p}`) | {{{{param.{p}.prior_mean:2}}}} | {band(f'param.{p}')} |" for p, lab in PARAMS],
        "SCEN": [f"| {lab} | {band(sc.format(s, 'y', 'first_year'))} | {{{{scen.{s}.y.third_year.median:2}}}} | "
                 f"{{{{scen.{s}.y.tenth_year.median:2}}}} | {band(sc.format(s, 'x', 'first_year'))} | "
                 f"{band(sc.format(s, 'm', 'first_year'))} | {band(sc.format(s, 'pc', 'after_four_quarters'))} |"
                 for s, lab in SCEN],
        "BACK": [f"| {lab} | {gl} | {{{{backtest.{v}.{g}.ratio:2}}}} | {{{{backtest.{v}.{g}.cover_dsge:0}}}} | "
                 f"{{{{backtest.{v}.{g}.cover_bvar:0}}}} |" for v, lab in VARS for g, gl in GROUPS],
        "SENS": [f"| {lab} | " + " | ".join(f"{{{{sens.{c}.{q}:{d}}}}}" for q, d in SENS_COLS) + " |" for c, lab in SENS],
        "FC": [f"| {lab} | {{{{forecast.{v}.dsge:1}}}} | {{{{forecast.{v}.bvar:1}}}} |" for v, lab in VARS]
        + ["| GDP | {{forecast.y.dsge:1}} | not a target |"],
    }


def fill(text: str, results: dict) -> str:
    for k, rows in tables().items():
        text = text.replace(f"@{k}@", "\n".join(rows))

    def one(m):
        x = round(results[f"findsge.{m[1]}"]["value"], int(m[2]))
        return f"{x + 0.0:.{m[2]}f}"            # + 0.0 turns -0.0 into 0.0
    return re.sub(r"\{\{([\w.]+):(\d)\}\}", one, text)


if __name__ == "__main__":
    res = json.loads((ROOT / "results" / "results.json").read_text(encoding="utf-8"))["results"]
    NOTE.write_text(fill((ROOT / "findsge" / "note.md.in").read_text(encoding="utf-8"), res), encoding="utf-8")
