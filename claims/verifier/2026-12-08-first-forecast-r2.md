| file:line | claim as written | backing (result id or evidence file) | verdict | why |
|---|---|---|---|---|
| notes/2026-12-08-first-trade-forecast.md:846-848 | "the smallest Diebold-Mariano p-values against the random walk are for `ets` on exports in volume at long horizons (0.01 at h8, RMSE ratio 0.75 at h13)" | fc.2026-12-08_342d393c.FI_EXP_VOL_SA.bt.ets.h13.dm_p and .h8.dm_p | MISMATCH | The smallest p-value is ets h13, 0.00098, and the note never states it. The 0.01 it does quote is h8 (0.0116). The RMSE ratio 0.75 (0.754) is also h13, so the sentence mixes horizons and understates the strongest result. |

Reviewed: notes/2026-12-08-first-trade-forecast.md:627-633,637-649,655-666,670-703,707-775,781-850,854-881,885-920
Claims checked: about 25 groups of figures (roughly 700 values); failures: 1 (1 MISMATCH).
Also noted (no verdict): "too wide (coverage well above nominal)" holds clearly for exports volume, only mildly for several imports-volume models (87 to 88%).
