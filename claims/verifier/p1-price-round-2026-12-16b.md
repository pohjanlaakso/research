| file:line | claim as written | backing | verdict | why |
|---|---|---|---|---|
| notes/2026-12-16-p1-price-round.md:21-22 | "P1 follows H. Freystätter, 'Price setting behavior in an open economy and the determination of Finnish foreign trade prices', a Bank of Finland study" | notes/evidence/finnish-trade-prices-competitiveness.md | UNBACKED | The saved quote gives the title and the sticky-price abstract. It does not name Freystätter or say the study is from the Bank of Finland. The author attribution has no saved quote. |
| notes/2026-12-16-p1-price-round.md:37 | "[MODEL] The round was registered before any model was coded or run" | none | MISLABELLED | This is a process fact about the repository. It is not model output, and no artifact or evidence shows the registration order. |

Every figure in the Results section has a matching entry in results.json (units "ratio" or "p-value", model kind, script forecasting/price/score_p1.py). Checked against the artifact values:
- Ratio tables, lines 56-87: all 5 tables match after rounding. Examples: PTECM vs B1 export short is 1.035 (shown as 1.04), PTECM vs P1 export medium is 0.9968 (shown as 1.00), and P1 vs B1 import short is 1.148 (shown as 1.15).
- Holm p-values, line 48: all 24 p_holm values are 1.0. The smallest unadjusted p-value is 0.287 (H-1303), which is the minimum of all 24.
- 80% coverage, lines 89-91: all 8 values match after rounding. PTECM is 0.629 and 0.616, P1 is 0.626 and 0.594, B1-CPB-L2 is 0.675 and 0.701, and BENCH is 0.722 and 0.677.
- Holdout, lines 93-95: the ratios 0.646, 0.783, 1.188 and 1.347 match 0.65, 0.78, 1.19 and 1.35. The counts n=3 (short) and n=6 (nowcast) also match.
- Interpretation, lines 99-106: no new figures; the directional statements agree with the artifacts.

Not checked: the description of the opponents' forecasts (internal repository context); the series descriptions in the [OBS] Data bullets (lines 28-33) against data/series.toml.

Reviewed: notes/2026-12-16-p1-price-round.md:21-22,37,48-91,93-95,99-106

Claims checked: about 75 (66 distinct figures and 9 other claims). Failures: 1 UNBACKED, 1 MISLABELLED.
