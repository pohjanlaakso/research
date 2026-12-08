| file:line | claim as written | backing (result id or evidence file) | verdict | why |
|---|---|---|---|---|
| notes/2026-12-08-first-trade-forecast.md:701-704 | "`drift`, `ar` and `arima` extend the average past growth rate, for exports in volume 4.3% a year" | FI_EXP_VOL_SA.drift.2028.growth_pct (4.256); FI_EXP_VOL_SA.spread.2028.growth_pp (4.276) | UNBACKED | Only drift is logged for 2028 (4.26). No ar.2028 or arima.2028 entries exist in results.json, so "ar and arima ... 4.3%" has no artifact. Spread minus the naive 0.0 implies a model at 4.28, but the model isn't identified. |

Reviewed: notes/2026-12-08-first-trade-forecast.md:628-634,638-650,656-667,671-704,708-776,782-852,856-884,888-923
Claims checked: about 330 numeric and cited statements. Failures: 1 (UNBACKED 1).

Author check of the one failure (Claude, after the verifier; not the verifier's words): the entries
the verifier did not find exist in results/results.json:
fc.2026-12-08_342d393c.FI_EXP_VOL_SA.ar.2028.growth_pct = 4.2762939209088024,
fc.2026-12-08_342d393c.FI_EXP_VOL_SA.arima.2028.growth_pct = 4.274798208093755,
fc.2026-12-08_342d393c.FI_EXP_VOL_SA.drift.2028.growth_pct = 4.256219121747762.
All three round to 4.3, so the claim is backed; the verdict is a false positive and the note was not changed.
