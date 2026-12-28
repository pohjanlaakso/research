| file:line | claim as written | backing (result id or evidence file) | verdict | why |
|---|---|---|---|---|
| notes/2026-12-22-finland-dsge.md:53 | "Export market share 5 percent lower" (also :54 "Government consumption up 1 percent of GDP"), no duration given; :46 silent | findsge/report_2026Q3.py `shock()`; output/scenarios.csv | MISMATCH | Sized on first quarter only, then fades; exports -4.89 year 1, -1.40 year 10. Reads as lasting, like the demand and euro rows |
| notes/2026-12-22-finland-dsge.md:74 | "the average ratio is 1.03" | findsge.backtest.mean_ratio | MISMATCH | Transform is "geometric mean over groups"; prose says "average" |
| notes/2026-12-22-finland-dsge.md:99 | "Priors are project choices, listed in `findsge/model.py`" | findsge/README.md section 4 | MISMATCH | README: where a parameter is also in Aino 2.0 its prior is used |
| notes/2026-12-22-finland-dsge.md:93 | "Part of the reason is that they leave out parameter uncertainty" | none (no run with parameter uncertainty) | MISLABELLED | Untested causal claim stated as fact under [INTERP] |

Reviewed: notes/2026-12-22-finland-dsge.md:1-123

Checked all numbers, both quotes and the model statements on lines 19-118: 4 failures (3 MISMATCH, 1 MISLABELLED, 0 UNBACKED).
