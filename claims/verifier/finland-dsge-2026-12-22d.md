| file:line | claim as written | backing (result id or evidence file) | verdict | why |
|---|---|---|---|---|
| notes/2026-12-22-finland-dsge.md:108 | In this project's pinned data the world trade, foreign price and energy series do not cover the last quarter | forecasting/competition/round3.py | MISMATCH | Q3 is dropped by the code's release-lag cut-off, not missing from pinned data |
| notes/2026-12-22-finland-dsge.md:91 | A published study finds less than half of that | notes/evidence/finland-dsge.md (zewdip:877) | MISMATCH | Quote is euro-area HICP after a euro NEER fall, not Finland; note does not say so |
| notes/2026-12-22-finland-dsge.md:117 | A study of the euro's exchange rate finds a smaller effect on consumer prices than this model | notes/evidence/finland-dsge.md (zewdip:877) | MISMATCH | Same: euro-area HICP compared with Finnish consumer prices without saying so |
| notes/2026-12-22-finland-dsge.md:46 | Every path is a sequence of surprises: in each quarter people expect the foreign variables to follow their usual dynamics | findsge/report_2026Q3.py scenarios() | MISMATCH | Market-share and government paths are a single impulse response, not repeated surprises |

Reviewed: notes/2026-12-22-finland-dsge.md:1-123

Claims checked: 64 (table rows counted once each); 4 failures: 4 MISMATCH, 0 UNBACKED, 0 MISLABELLED.
