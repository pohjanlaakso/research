| file:line | claim as written | backing | verdict | why |
|---|---|---|---|---|
| notes/2026-12-10-trade-model-literature-review.md:221-223 | "International Monetary Fund and Bank of Finland papers (both sites refuse GitHub's servers)" | docs/literature/screening.csv (E7 rows) | UNBACKED | The log records only "download failed: HTTP 403" (IMF, bof.fi) and "HTTP 405" (elibrary.imf.org). It never says the cause is a refusal of GitHub's servers. The causal explanation is stated as fact with no source. |
| notes/2026-12-10-trade-model-literature-review.md:223 | "National Bureau of Economic Research papers (site down for maintenance during the review)" | docs/literature/screening.csv rows 24, 47, 67, 82 | UNBACKED | The log says only "NBER site down". "For maintenance" has no support. |
| notes/2026-12-10-trade-model-literature-review.md:221-224 | Gap list names only IMF, Bank of Finland and NBER as unreadable under code `E7` | docs/literature/screening.csv rows 3, 183, 186, 203 | MISLABELLED | The `[INTERP]` gap statement is incomplete. Kansas City Fed and St. Louis Fed papers also carry E7 ("download failed: HTTPSConnectionPool"). They are not disclosed, though row 186 (St. Louis Fed, AI and inflation forecasts) and row 183 (Kansas City Fed, ML approaches to macro forecasting) were marked "include" at title screen. The note says "None of their findings are used", and the data-gap disclosure is partial. |

Reviewed: notes/2026-12-10-trade-model-literature-review.md:36-39,49-57,61-88,92-134,138-147,151-162,166-176,180-217,221-229

Other prose figures checked and fine: "twenty queries" (Q01-Q20 in docs/literature/protocol.md and screening.csv); "two-thirds" and "half" (the evidence says "three of the six"); "pinned vintage" (many series are pinned in data/series.toml, one vintage each). The note has no figures needing results/results.json. I could not read it (425KB) and did not search it.

Claims checked: about 55 (every cited paper and quote in the note, plus the process counts and the data-gap statements). Failures: 2 UNBACKED, 1 MISLABELLED, 0 MISMATCH.
