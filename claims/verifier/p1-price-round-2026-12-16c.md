| file:line | claim as written | backing | verdict | why |
|---|---|---|---|---|
| notes/2026-12-16-p1-price-round.md:37-39 | "[OBS] In the branch history the registration commit (forecasting/price/settings_p1.toml and hypotheses H-1301 to H-1324, Holm within one family) comes before the commit with the model code." | none (no git repo at /workspace/research, no evidence file or result) | UNBACKED | I could not check the commit order. H-1301 to H-1324 do exist in results.json, but nothing saved shows the order of commits. |

Reviewed: notes/2026-12-16-p1-price-round.md:21-24,28-33,37-47,51-52,55-98,102-117

Checks that passed:
- MASE ratio tables (lines 57-89): all 30 expanding-window ratios match results.json after rounding.
- 80% interval coverage (lines 92-94): all eight values match the coverage80 entries.
- Holdout (lines 96-98): ratios 0.65, 0.78, 1.19 and 1.35 match 0.6463, 0.7827, 1.1883 and 1.3467; n=3 short, n=6 nowcast.
- Holm and p-values (lines 51-52): all 24 p_holm entries equal 1.0; smallest p_value H-1303 at 0.287 (0.29).
- Citation (lines 21-24): evidence file has the Source URL and the sticky-price quote.
- Truncated-kernel statement (lines 45-47): docs/forecast-methods.md:144 matches.
- INTERP lines (102-109): no new figures; directional statements agree with the artifacts.

Claims checked: about 70. Failures: 1 UNBACKED, 0 MISMATCH, 0 MISLABELLED.
