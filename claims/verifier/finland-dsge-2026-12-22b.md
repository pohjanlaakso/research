| file:line | claim as written | backing (result id or evidence file) | verdict | why |
|---|---|---|---|---|
| notes/2026-12-22-finland-dsge.md:20 | "Bands below use 200 of the draws." | findsge.settings.draws_used; findsge/report_2026Q3.py | MISMATCH | Only scenario and variance-share results use the 200. Parameter bands use all 8000. Backtest and forecast bands use the posterior mode. |
| notes/2026-12-22-finland-dsge.md:58 | "Mean absolute scaled error of the DSGE ... Coverage ... inside each model's 80 percent band" (also the forecast at l.78) | findsge/backtest.py; analysis.forecast | MISLABELLED | [MODEL] text omits that these are the DSGE at its posterior mode, with bands excluding parameter uncertainty |
| notes/2026-12-22-finland-dsge.md:89 | "a weak economy now recovers: after a lasting fall in world demand ... part of the loss is regained" | findsge.scen.demand_minus1.y.* | MISMATCH | Overstated: GDP is -0.42 in year 1, -0.69 in year 3 and still -0.62 in year 10 |
| notes/2026-12-22-finland-dsge.md:99 | "Priors are project choices, modelled on those of the Bank of Finland's Aino 2.0" | notes/evidence/finland-dsge.md | UNBACKED | No saved quote on Aino's priors |
| notes/2026-12-22-finland-dsge.md:104 | "The largest split R-hat is above the strictest thresholds in use" | none | UNBACKED | External convention with no Source or quote |

Reviewed: notes/2026-12-22-finland-dsge.md:1-123

About 73 claims checked (each table row counted once), 5 failures: 2 MISMATCH, 2 UNBACKED, 1 MISLABELLED.
