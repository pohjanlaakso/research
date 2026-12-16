| file:line | claim as written | backing | verdict | why |
|---|---|---|---|---|
| notes/2026-12-16-round-six-mixed-frequency-bvar-with-fat-tails-and-bridge-equ.md:56 | "[the fat-tail part] widens the price bands towards their nominal level" | comp.r6.coverage.MF-OSV.FI_IMP_PRICE_SA.nowcast (0.835), comp.r6.coverage.B1-CPB-L2.FI_IMP_PRICE_SA.nowcast (0.688); summary.md Q-OSV coverage 0.79 | UNBACKED | Only coverage is computed, not band width. The coverage entries are for MF-OSV and the baseline, so they do not isolate the fat-tail part. The Q-OSV 0.79 is only in summary.md, not in results.json. |
| notes/2026-12-16-round-six-mixed-frequency-bvar-with-fat-tails-and-bridge-equ.md:75 | "[INTERP] ... smallest effective sample size over origins is 4 draws" | comp.r6.diag.MF-OSV.expanding.lambda_ess_min (4.165) | MISLABELLED | The figure matches the artifact, but it is a new number inside an [INTERP] block. It should sit under [OBS] or [MODEL]. |

Reviewed: notes/2026-12-16-round-six-mixed-frequency-bvar-with-fat-tails-and-bridge-equ.md:15-21,24-28,32-43,47-61,65-78,82-88

All other figures match results.json and the summary table. The ratios 0.83, 0.79, 1.16, 1.22, 0.76, 1.12, 0.71, 0.68 and 1.17 match, as do the Holm p-values 0.099 and 0.025, the win counts 0 and 2, the candidate flags and the coverage values 0.83 and 0.69. The release-lag description matches release_lags.txt, and the registration claims match settings_r6.toml. The produced_by script forecasts/competition/r6_score.py exists. The note has no external citations or URLs, so there are none to check against notes/evidence/. I did not check the "hypotheses/" reference or the proposal's stated expectations.

Claims checked: about 30; 2 failures (1 UNBACKED, 1 MISLABELLED).
