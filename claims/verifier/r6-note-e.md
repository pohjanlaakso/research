No failing claims found.

Reviewed: notes/2026-12-16-round-six-mixed-frequency-bvar-with-fat-tails-and-bridge-equ.md:15-19,24-28,32-43,47-64,68-83,87-93

Checks done:
- Every figure in the results section matches its results.json entry to the rounding shown: MF-OSV price nowcast ratios 0.831 and 0.789, import-price p_holm 0.0986; MF-OSV export volume ratios 1.162 (short) and 1.225 (medium); A1 price nowcast ratios 0.714 and 0.682, p_holm 0.0248 and 0.0249; A1 export volume short ratio 1.171; stage-1 wins (MF-OSV 0, A1 2) and candidate flags (both 0); MF-OSV vs Q-OSV import price nowcast ratio 0.762; Q-OSV vs B1-CPB-L2 export volume medium ratio 1.124; coverage 0.835 vs 0.688 (80% interval, stored as 10%-90% share); lambda ESS 4.16 given as 4 draws.
- Units, periods (origins 2012Q4-2026Q2, expanding) and produced_by (forecasts/competition/r6_score.py) are consistent with the prose. I did not read the script itself.
- The text agrees with summary.md on the 1.05 veto, mixed Q-OSV price ratios, MF-OSV coverage not closer to nominal in every price cell (export price 0.89 vs 0.76), and "almost every cell" worse for late1/late2 volumes (one cell better: import volume nowcast in late1).
- Release-lag statements agree with release_lags.txt: only price_m and price_x have a month of the new quarter (lag 0, 1 month seen); reer ends 2026-09, the others 2026-07 or 2026-08.
- Registration and origin statements agree with settings_r6.toml. The proposal doc supports the expected price-nowcast gain.
- No notes/evidence citations; no external claims need one.
- Labelling acceptable: [OBS] lines contain no figures, [INTERP] lines introduce no new figures.

Not checked: the `hypotheses/` directory the note cites.

Claims checked: about 25, 0 failures.
