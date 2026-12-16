No failing claims.

Reviewed: notes/2026-12-16-round-six-mixed-frequency-bvar-with-fat-tails-and-bridge-equ.md:13-92

Checked: 18 numeric claims against `results/results.json`. Each matches its entry's value, units and period.
- The 18 are: MF-OSV export and import price nowcast ratios 0.83 and 0.79; the import price p_holm 0.099; export volume ratios 1.16 and 1.22; 0 wins and not a candidate; A1 price ratios 0.71 and 0.68; adjusted p 0.025; 2 wins and not a candidate; A1 export volume short ratio 1.17; MF-OSV against Q-OSV import price 0.76; Q-OSV export volume medium 1.12; interval coverage 0.83 against 0.69; lambda ESS 4.
- The 1.05 veto, the 2012Q4-2026Q2 scored window and 2026Q3 registered origins match `settings_r6.toml`.
- The release-lag statements match `release_lags.txt`. Only price_x and price_m have a month of T+1 seen. The other inputs end by 2026-09, which is quarter T.
- The late1/late2 "worse in almost every cell" statement matches `summary.md`. Only the late1 import volume nowcast improves, 1.045 against 1.056.
- `forecasts/competition/r6_score.py` exists and is the `produced_by` for these entries. Every entry I looked at has `"kind": "model"`, and no figure in the prose is labelled [OBS].
- The note cites no external sources, so there is nothing to check in `notes/evidence/`.

Not checked: the claims about the round-six proposal and the `hypotheses/` directory (lines 19 and 68). I was not given those files.

0 failures (18 claims checked).
