## Code review c4ed3cca85bf4f21 (claude-opus-5-5, 2026-12-11T16:59:29Z)

Status: **OK**. Scope: 50 file(s).

No blockers; no look-ahead. Main gap: evaluation wiring behind hypothesis p-values untested. Minor: volume units on FINAL records, unchecked BVAR optimiser, sum-of-medians value paths, period label.

| id | severity | category | file:line | issue | counted | dismissed |
|---|---|---|---|---|---|---|
| F1 | major | tests | forecasting/competition/evaluate.py:96 | No test of group_loss/compare/hyptest wiring (hmax mapping, published filter, sign). | yes |  |
| F2 | minor | correctness | forecasting/competition/report.py:141 | Live FINAL point/interval records use 'EUR million' for volume targets too. | yes |  |
| F3 | minor | correctness | forecasting/competition/models.py:188 | B1 L-BFGS-B success never checked or counted. | yes |  |
| F4 | minor | math | forecasting/competition/models.py:351 | ECM value forecasts add median price to median volume (sum of medians). | yes |  |
| F5 | minor | correctness | forecasting/competition/hyptest.py:67 | H-* period label copies registered sample, overstating the DM sample actually used. | yes |  |
