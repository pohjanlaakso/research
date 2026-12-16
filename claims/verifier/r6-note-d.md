| file:line | claim as written | backing (result id or evidence file) | verdict | why |
|---|---|---|---|---|
| notes/2026-12-16-round-six-mixed-frequency-bvar-with-fat-tails-and-bridge-equ.md:57 | "MF-OSV's price intervals are closer to their nominal level than the baseline's" | forecasts/competition/r6/summary.md coverage table (80% interval); comp.r6.coverage.* covers only import price nowcast (0.835 vs 0.688) | MISMATCH | The general claim is backed only for the import price nowcast. For the export price nowcast, B1-CPB-L2 covers 0.76 (0.04 from 0.80) and MF-OSV covers 0.89 (0.09 from 0.80), so the baseline is closer. The sentence should be limited to the import price or to the cells where it holds, and the export price coverage has no results.json entry. |

Reviewed: notes/2026-12-16-round-six-mixed-frequency-bvar-with-fat-tails-and-bridge-equ.md:17-19,24-27,32-43,47-64,68-74,75-77,78-83,87-93

Everything else was checked against results.json, summary.md, release_lags.txt and settings_r6.toml and matches. That covers the ratios 0.83, 0.79, 1.16, 1.22, 0.76, 1.12, 0.71, 0.68 and 1.17, the Holm p values 0.099 and 0.025, the win counts 0 and 2, and the candidate flags (both 0). It also covers coverage 0.83 vs 0.69 for the import price nowcast, the lambda ESS minimum of 4 (value 4.16), and the origins 2012Q4-2026Q2 with registered origins to 2026Q3. The release-lag description is supported: only price_m and price_x show a month of T+1 seen. The late1/late2 volume statement is supported, since 5 of 6 late1 volume cells are worse than MF-OSV and all late2 cells are. The note cites no external sources, so there was nothing to check in notes/evidence/.

Claims checked: about 30; 1 failure (1 MISMATCH, 0 UNBACKED, 0 MISLABELLED).
