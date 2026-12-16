| file:line | claim as written | backing (result id or evidence file) | verdict | why |
|---|---|---|---|---|
| notes/2026-12-16-round-six-mixed-frequency-bvar-with-fat-tails-and-bridge-equ.md:46 | "MF-OSV is clearly better on price nowcasts" | comp.r6.r6-mfosv-vs-b1-cpb-l2.FI_*_PRICE_SA.nowcast.p_holm | MISLABELLED | Ratios 0.83 and 0.79 match. Holm p-values are 0.223 and 0.099, and the note itself says nothing is significant. "Clearly" is a judgement stated as model fact. |
| notes/2026-12-16-round-six-mixed-frequency-bvar-with-fat-tails-and-bridge-equ.md:54 | "The fat-tail part alone does not improve point forecasts (Q-OSV's export volume medium ratio ... is 1.12)" | summary.md "Reported, not decisive" table | MISMATCH | 1.12 is right (1.1236) but it is one volume cell. Q-OSV's export price medium ratio is 0.898 (below 1), so the general claim is broader than the cited cell. |
| notes/2026-12-16-round-six-mixed-frequency-bvar-with-fat-tails-and-bridge-equ.md:42 | "Origins 2012Q4 to 2026Q2" | forecasts/competition/r6/summary.md vs settings_r6.toml | MISMATCH | summary.md and results.json say 2012Q4-2026Q2. settings_r6.toml [scoring].stage1 says "origins 2012Q4-2026Q3". The note follows the summary and does not flag the conflict. |
| notes/2026-12-16-round-six-mixed-frequency-bvar-with-fat-tails-and-bridge-equ.md:64-65 | "Both new models confirm the proposal's expectation: at our cut-off only the price indices reach into the new quarter" | none (no evidence file, no results entry) | UNBACKED | The proposal's expectation is not quoted in notes/evidence/. The cut-off claim has no artifact behind it. The Data section lists other monthly inputs (CPB, industrial production, REER) and the claim is not reconciled with them. |

Reviewed: notes/2026-12-16-round-six-mixed-frequency-bvar-with-fat-tails-and-bridge-equ.md:15-19,24-26,32-40,42,46-60,64-74,78-84

Claims checked: about 30. Failures: 2 MISMATCH, 1 MISLABELLED, 1 UNBACKED (4 total).

Passing, not listed:
- Every figure in the note's results list matches its results.json value up to rounding: ratios 0.83, 0.79, 1.16, 1.22, 0.76, 0.71, 0.68 and 1.17; adjusted p 0.099 and 0.025; coverage 0.83 against 0.69; wins 0 and 2; minimum effective sample size 4 (4.16).
- The 1.05 veto in settings_r6.toml and the candidate flags (0 for both models) match.
- The note makes no external citations.
- The late1/late2 volume claim at line 81 is mostly supported by summary.md. The exception is the late1 import volume nowcast, which improves slightly (1.045 against 1.056).
