---
title: "Competing models, round one: forecast of Finland's exports and imports"
question: What do the first competing models (Bayesian VAR, error-correction equations, threshold error correction, machine learning on their errors, regularised regressions) forecast for Finland's quarterly exports and imports to the end of 2029, and do any of them beat the univariate benchmark?
author: Claude (requested by Tatu)
created: 2026-12-11
status: draft
series: [FI_QNA_EXP_Q, FI_QNA_IMP_Q, FI_QNA_DEMAND_Q, FI_TULLI_SITC1_HIST_M, FI_TULLI_SITC1_M, FI_PRICE_EXPIMP_M, WORLD_CPB_WTM_M, FIN_UNIDO_IIP_SA_M, DEU_UNIDO_IIP_SA_M, SWE_UNIDO_IIP_SA_M, USA_UNIDO_IIP_SA_M, NLD_UNIDO_IIP_SA_M, CHN_UNIDO_IIP_SA_M, NOR_UNIDO_IIP_SA_M, POL_UNIDO_IIP_SA_M, GBR_UNIDO_IIP_SA_M, FI_BIS_EER_M, BIS_EER_WEIGHTS_BROAD, FI_NAIO_USE_BP_IMP_A, FI_NAIO_USE_BP_TOTAL_A]
results: []
---

# Competing models, round one: forecast of Finland's exports and imports

## Question

What do the first competing models forecast for Finland's quarterly exports and
imports to the end of the forecast horizon, and do any of them beat the univariate
benchmark?

**Short answer.** [INTERP] Not yet. In the backtest no round-one model has smaller
errors than the univariate benchmark ensemble for export volume at any horizon, and the
combination's errors are at or above the benchmark's for most targets and horizons (no
significance test against the benchmark is run in this round). The forecast below is therefore
mostly the benchmark: for export volume it is the benchmark exactly, and for imports
and export value it mixes in the models that did better than the benchmark in the past
at a given horizon. This is a real result, not a failure of the setup: the design
already expected simple benchmarks to be hard to beat one to three years out. The
design's models for the first quarters (bridge equations, the factor model, the
three-step machine-learning chain, the LSTM) are not built yet.

## Data

- [OBS] Targets: quarterly national accounts, exports (P6K) and imports (P7R) of goods
  and services, volume (constant reference-year prices) and current prices, seasonally and
  working-day adjusted as published by Statistics Finland, EUR million (`FI_QNA_EXP_Q`,
  `FI_QNA_IMP_Q`). The last published quarter is 2026Q3.

[OBS] Latest observations.
| target | level 2026Q3, EUR million | vs a year earlier, % |
|---|---:|---:|
| Exports, volume | 25,232 | -0.6 |
| Exports, current prices | 33,363 | 8.0 |
| Imports, volume | 26,715 | 11.2 |
| Imports, current prices | 34,836 | 18.5 |

- [OBS] Inputs (all pinned in `data/series.toml`): demand components (`FI_QNA_DEMAND_Q`),
  Customs trade values, export and import price indices, CPB world trade, UNIDO
  industrial production for Finland and eight partners, the BIS real effective
  exchange rate and trade weights, and Eurostat use tables for import contents.

## Model output

### How the forecasts were made

- [MODEL] Design v5 (`docs/design/trade-models-v2.md`) with the frozen settings in
  `forecasting/competition/settings.toml`. Round one builds the univariate benchmark
  ensemble (`BENCH`), B1 (Bayesian VAR in log levels with pandemic variance scaling),
  B2 (error-correction equations), B3 (threshold error correction), C3 (B2 plus
  gradient boosting on B2's known errors), and D1, D2, D3 (PCA regression, ridge,
  lasso). Code: `forecasting/competition/`.
- [MODEL] Backtest: 55 quarterly origins with a published outcome, each model
  re-estimated at every origin on data published by that origin's cut-off only, for 13
  quarters ahead. Expanding window is the headline. A rolling window of 40 quarters is
  the robustness check. A test replaces all data after the cut-off with random numbers
  and requires every model's forecast to stay the same
  (`tests/test_competition_leakage.py`).
- [MODEL] Combination, chosen in real time: at each origin and horizon a model enters
  if its past error at that horizon (outcomes published by then, at least 8 of them)
  is below the benchmark's; if none does, the combination is the benchmark. Members are
  averaged with equal weights. The 80% intervals are quantiles of the combination's
  own past errors at that horizon.
- [MODEL] Figures are written by `forecasts/competition/r1_expanding.py` and
  `forecasts/competition/r1_rolling.py` and recompute in CI.

### Forecast, annual growth

[MODEL] Combination, growth of the annual mean, %. For 2026 three quarters are
observed and only 2026Q4 is forecast.
| target | 2026 | 2027 | 2028 | 2029 |
|---|---:|---:|---:|---:|
| Exports, volume | 4.3 | 1.9 | 3.1 | 3.1 |
| Exports, current prices | 11.3 | 2.9 | 3.8 | 3.8 |
| Imports, volume | 9.7 | 2.8 | -0.1 | 1.3 |
| Imports, current prices | 15.5 | 9.0 | 1.1 | -2.8 |

[MODEL] Benchmark alone, for comparison.
| target | 2026 | 2027 | 2028 | 2029 |
|---|---:|---:|---:|---:|
| Imports, volume | 9.7 | 6.7 | 2.9 | 2.8 |
| Imports, current prices | 15.5 | 10.6 | 4.4 | 4.3 |

### Forecast, fourth quarters, EUR million with 80% interval

[MODEL] Combination.
| target | 2026Q4 | 2027Q4 | 2028Q4 | 2029Q4 |
|---|---:|---:|---:|---:|
| Exports, volume | 25,741 (24,816 to 26,930) | 26,484 (24,608 to 28,983) | 27,293 (24,998 to 31,067) | 28,131 (25,925 to 32,840) |
| Exports, current prices | 35,052 (33,658 to 37,650) | 35,062 (30,856 to 41,159) | 36,394 (32,693 to 46,255) | 37,792 (33,774 to 51,585) |
| Imports, volume | 27,035 (26,203 to 28,123) | 26,683 (24,290 to 29,463) | 26,941 (23,455 to 29,675) | 27,241 (24,428 to 30,697) |
| Imports, current prices | 35,796 (34,229 to 37,389) | 36,021 (32,858 to 45,460) | 39,484 (34,805 to 52,507) | 36,413 (32,938 to 46,758) |

- [INTERP] The import paths are uneven (for example the dip in 2029 for imports at
  current prices) because the set of members changes from one horizon to the next: at
  some horizons the combination is the benchmark, at others the error-correction
  models, which forecast much slower import growth. This is a property of the
  registered combination rule, not of the economy.

### Backtest: accuracy relative to the benchmark

[MODEL] Mean scaled absolute error relative to the benchmark (below 1 = better than
the benchmark), expanding window. Nowcast = one to two quarters ahead, short = three to
five, medium = six to thirteen.
| target, horizon | B1 | B2 | C3 | D1 | combination | combination, rolling |
|---|---:|---:|---:|---:|---:|---:|
| Exports volume, nowcast | 1.08 | 1.26 | 1.39 | 1.13 | 1.02 | 1.02 |
| Exports volume, medium | 1.25 | 1.43 | 1.35 | 1.35 | 1.20 | 1.31 |
| Imports volume, nowcast | 1.17 | 0.99 | 1.06 | 1.03 | 1.02 | 0.88 |
| Imports volume, short | 1.20 | 0.96 | 1.00 | 1.16 | 1.02 | 0.86 |
| Imports volume, medium | 1.38 | 0.97 | 1.05 | 1.18 | 1.15 | 0.93 |
| Imports value, medium | 1.32 | 1.10 | 1.07 | 0.98 | 0.99 | 1.22 |

- [MODEL] B3, the threshold error-correction model, is unstable: at origins around the
  pandemic its paths explode, and its medium-horizon error for export volume is
  14069.81 times the benchmark's. B3 did not fall back to B2 at any origin (0
  fallbacks), so the explosions come from the estimated regimes themselves.
- [MODEL] Real-time 80% interval coverage of the combination is 72.8% for export
  volume at the nowcast horizons and 59.2% at the medium horizons, so the intervals are
  too narrow, more so further out.

### Head-to-head tests

- [MODEL] The registered tests whose models all exist in round one were run: C3
  against B2, C3 against B3, and B3 against B2, for the four targets and three
  horizon groups (hypotheses `H-0049` to `H-0072` and `H-0181` to `H-0192`). None
  rejects: the smallest one-sided p-value is 0.146 (`H-0062`, C3 against B3, export
  volume, short horizons), and every Holm-adjusted p-value within its family is 1.
  Machine learning on the error-correction model's errors does not improve on it,
  and the threshold version does not improve on the linear one.
- [INTERP] The tests of the two sides, of the combination and of the frontier
  methods (H1, H3, H4, H5 and most of H2) wait for round two, when the missing models
  exist; running them now would test combinations other than the registered ones.

## Interpretation

- [INTERP] For now, the most defensible numbers are the benchmark's for export volume
  and, where the combination departs from it, the gap between the two is the measure
  of model disagreement rather than a signal. The error-correction equations (B2) are
  the only round-one model with errors below the benchmark's for import volume in
  every horizon group of the expanding window, and they also do better than the
  benchmark for imports at current prices in the rolling window at the nowcast and
  short horizons.
- [INTERP] The import equations are held back by their forecast drivers: domestic
  demand and relative prices beyond the origin come from simple autoregressions, not
  from a model of domestic demand.

## Data gaps

- Monthly indicators enter only as complete quarters; the ragged edge within a quarter
  is not used yet (it matters most for nowcasts, the A-models' strength).
- Import contents are direct shares from the use tables, not total (Leontief) import
  contents; the first origins have no published table and use unweighted demand.
- Only one data vintage is pinned, so the targets' later revisions and Statistics
  Finland's seasonal adjustment leak into the backtest history for every model alike.
- Not built yet: A1, A2, A3, C1, C2, E1 (unobserved components, registration amendment
  pending) and the B1 variants.

## Sources

- No external sources beyond the pinned data; the design's literature is in
  `notes/2026-12-10-trade-model-literature-review.md`.
