| file:line | claim as written | backing | verdict | why |
|---|---|---|---|---|
| notes/2026-12-16-p1-price-round.md:104-105 | "The opponents' forecasts come from code on the round-five branch" | forecasting/price/settings_p1.toml:10-12 | MISMATCH | Settings say the opponents are cached outputs of "rounds three and three-b ... branch of PR #34". Line 36 says "round-three outputs". Nothing mentions round five. |
| notes/2026-12-16-p1-price-round.md:15,34 | "Freystätter's pricing equation as its restricted case (P1)" | notes/evidence/ (none) | UNBACKED | No saved Source/quote mentions Freystätter or this equation. A grep of evidence/ for "Freyst" found nothing. |
| notes/2026-12-16-p1-price-round.md:106-107 | "a proxy for ECB competitor prices, which this repo cannot fetch" | notes/evidence/ (none) | UNBACKED | No evidence block or data-availability record supports the ECB competitor-price claim. |
| notes/2026-12-16-p1-price-round.md:86-87 | "few origins have published outcomes" | results.json holdout entries | UNBACKED | No count is logged for the holdout origins. The holdout entries' `period` field reads "origins 2012Q4-2026Q3", the same as the expanding window. settings_p1.toml:22 gives holdout origins 2024Q4-2026Q3. |

Reviewed: notes/2026-12-16-p1-price-round.md:15,21-26,30-37,41-88,92-107
Checked and matching the artifacts:
- All 5 MASE-ratio tables (30 values) match the 30 `price.p1.expanding.*.ratio` entries at the 2-decimal rounding shown.
- Coverage: the 8 `coverage80` entries match the figures in the note.
- Holdout: 0.65, 0.78, 1.19 and 1.35 match the 4 holdout entries.
- p-values: the smallest unadjusted p is H-1303 at 0.287. All 24 Holm-adjusted p-values are 1.0.
- Metadata: `forecasting/price/score_p1.py` exists and writes these keys. The entries are `kind` "model", matching their [MODEL] labels.
- [INTERP] lines 92-99 add no new figures.

Claims checked: about 50 (numbers and citations); 4 failures: 1 MISMATCH, 3 UNBACKED, 0 MISLABELLED.
