No failing claims.

Claim table: empty. No MISMATCH, UNBACKED or MISLABELLED claims.

Reviewed: notes/2026-12-16-p1-price-round.md:21-23,28-33,37-47,51-98,102-109

Claims checked: about 100 numbers and citations. 0 failures.

- Tables (lines 59-89): all 60 MASE ratios match the price.p1.expanding.*.ratio entries, rounded to 2 dp (kind model, produced_by forecasting/price/score_p1.py, period decision origins 2012Q4-2024Q3).
- Lines 51-53: all 24 p_holm values are 1.0; smallest p_value H-1303 at 0.287 (shown 0.29); next H-1315 at 0.304.
- Lines 92-94 coverage80: PTECM 0.629/0.616, P1 0.626/0.594, B1 0.675/0.701, BENCH 0.722/0.677 match the note.
- Lines 96-98 holdout: short 0.646/0.783, nowcast 1.188/1.347; n 3 (short) and 6 (nowcast).
- Lines 45-47: docs/forecast-methods.md lines 144 and 175 describe the truncated kernel.
- Citation lines 21-23: evidence Source block and quote support the sentence.
- Labels fit; INTERP paragraphs add no new figures.

Minor, not failures: "both models are close to the opponents at most horizons" (line 103-104) is a judgement call given P1 import short ratios 1.14 and 1.15; references to round six's A1 and the top 10 are internal project context.
