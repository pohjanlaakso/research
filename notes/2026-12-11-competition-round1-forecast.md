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

**Short answer.** [INTERP] Not yet.

- [MODEL] In the expanding-window backtest no single round-one model has smaller
  errors than the univariate benchmark ensemble for exports in any horizon group. The
  real-time combination has smaller errors than the benchmark in two of the twelve
  target and horizon groups: export volume one to two quarters ahead (by less than one
  percent) and imports at current prices six to thirteen quarters ahead. No
  significance test against the benchmark is run in this round.
- [MODEL] The forecast is therefore mostly the benchmark: for export volume it is the
  benchmark exactly, and for imports it mixes in the models that did better than the
  benchmark in the past at a given horizon.
- [MODEL] None of the registered head-to-head tests that round one can run rejects
  after the Holm correction. The smallest corrected p-value is for machine learning on
  the error-correction model's errors (C3) against the threshold error-correction model
  (B3), imports at current prices, medium horizons.
- [MODEL] B3 has the largest error ratio of the round-one models in most target and
  horizon groups (`comp.r1.expanding.*.B3.*.ratio`).
- [INTERP] So even the closest test result says more about B3 than about C3. The design already
  expected simple benchmarks to stay hard to beat, and its models for the first quarters (bridge equations, the factor model,
  the three-step machine-learning chain, the LSTM) are not built yet.

## Data

- [OBS] Targets: quarterly national accounts, exports (P6K) and imports (P7R) of goods
  and services, volume (constant reference-year prices) and current prices, EUR million,
  the seasonally and working-day adjusted items defined in `forecasting/targets.toml`
  and `features/specs.toml` (`FI_QNA_EXP_Q`, `FI_QNA_IMP_Q`). The last published quarter is 2026Q3.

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

- [MODEL] Design v5 (`docs/design/trade-models-v2.md`) with the settings in
  `forecasting/competition/settings.toml`. Round one builds the univariate benchmark
  ensemble (`BENCH`), B1 (Bayesian VAR in log levels with pandemic variance scaling),
  B2 (error-correction equations), B3 (threshold error correction), C3 (B2 plus
  gradient boosting on B2's known errors), D1, D2, D3 (PCA regression, ridge, lasso)
  and E1 (univariate unobserved components: trend, damped cycle and irregular, Kalman
  filter). Code: `forecasting/competition/`.
- [MODEL] The error-correction models (B2, B3, C3) take the future paths of their
  drivers (foreign demand and the real exchange rate for exports, import-weighted
  demand and relative import prices for imports) from B1's posterior draws: each
  equation is iterated along every kept draw and the forecast is the median path. For
  this the two import drivers were added to B1. The monthly Customs values enter the
  models after our own seasonal adjustment, robust STL fitted at every origin on that
  origin's own window.
- [MODEL] Backtest: 55 quarterly origins with a published outcome, each model
  re-estimated at every origin on data published by that origin's cut-off only, for 13
  quarters ahead. Expanding window is the headline. A rolling window of 40 quarters is
  the robustness check; in it every estimate, the seasonal adjustment and the error
  scale use the window's data only. A test replaces all data after the cut-off with
  random numbers and requires every model's forecast to stay the same
  (`tests/test_competition_leakage.py`).
- [MODEL] Combination, chosen in real time: at each origin and horizon a model enters
  if its past error at that horizon (outcomes published by then, at least 8 of them)
  is below the benchmark's; if none does, the combination is the benchmark. Members are
  averaged with equal weights. The 80% intervals are quantiles of the combination's
  own past errors at that horizon.
- [MODEL] Figures are written by `forecasts/competition/r1_expanding.py` and
  `forecasts/competition/r1_rolling.py` and recompute in CI. The quarterly levels with
  their intervals are in `forecasts/competition/expanding_final.csv`.

### Changes to the registration, flagged for review

- [OBS] Four amendments were recorded in `settings.toml` (see its comments marked
  "Amended") and as `[[amendments]]` entries in every hypothesis file before the
  results above were final: import drivers from B1 and STL for the
  Customs values (both chosen by Tatu after the code review), the empirical interval
  method (the registered linear pool needs a predictive density from every member, and
  only B1 has one so far), and E1 as a standard competitor (approved by Tatu).
- [INTERP] The interval method is the one choice Tatu has not yet seen, and it is
  flagged for his review.

### Forecast, annual growth

[MODEL] Combination, growth of the annual mean, %. For 2026 three quarters are
observed and only 2026Q4 is forecast.
| target | 2026 | 2027 | 2028 | 2029 |
|---|---:|---:|---:|---:|
| Exports, volume | 4.27 | 1.86 | 3.06 | 3.07 |
| Exports, current prices | 11.37 | 2.83 | 3.81 | 3.83 |
| Imports, volume | 9.75 | 6.66 | 0.74 | 4.97 |
| Imports, current prices | 15.47 | 10.24 | -1.91 | -1.06 |

[MODEL] Benchmark alone, for comparison.
| target | 2026 | 2027 | 2028 | 2029 |
|---|---:|---:|---:|---:|
| Exports, volume | 4.27 | 1.86 | 3.06 | 3.07 |
| Exports, current prices | 10.33 | 3.80 | 3.81 | 3.83 |
| Imports, volume | 9.75 | 6.66 | 2.86 | 2.80 |
| Imports, current prices | 15.47 | 10.55 | 4.45 | 4.31 |

[MODEL] Single models, imports, volume.
| model | 2026 | 2027 | 2028 | 2029 |
|---|---:|---:|---:|---:|
| B1 | 9.23 | 2.97 | -0.64 | 0.24 |
| B2 | 9.56 | 2.61 | -2.73 | -0.10 |
| C3 | 11.11 | 6.71 | -2.48 | -0.10 |
| D1 | 9.51 | 2.91 | -0.67 | 1.72 |
| D2 | 9.58 | 4.66 | 1.25 | -0.99 |
| E1 | 9.66 | 6.24 | 3.61 | 3.61 |

[MODEL] Single models, imports, current prices.
| model | 2026 | 2027 | 2028 | 2029 |
|---|---:|---:|---:|---:|
| B1 | 14.98 | 6.33 | -0.83 | 0.41 |
| B2 | 15.35 | 6.05 | -3.10 | -0.30 |
| C3 | 17.02 | 10.25 | -2.85 | -0.30 |
| D1 | 15.00 | 6.24 | -2.42 | 2.86 |
| D2 | 15.09 | 7.45 | 1.58 | -1.84 |
| E1 | 15.03 | 8.79 | 5.29 | 5.29 |

- [MODEL] The set of members changes from one horizon to the next. For import volume
  the combination is the benchmark up to six quarters ahead, C3 alone seven to eight
  quarters ahead and the benchmark again from nine quarters
  (`forecasts/competition/expanding_final.csv`).
- [INTERP] That is why the import paths are uneven (import volume grows slowly in 2028
  and fast in 2029; imports at current prices fall in 2028). The unevenness most likely
  reflects the registered combination rule rather than a view about the economy: the
  path is a sequence of separate horizon forecasts, not one coherent scenario.

### Backtest: accuracy relative to the benchmark

[MODEL] Mean scaled absolute error relative to the benchmark (below 1 = better than
the benchmark), expanding window, on the origins where every step of the horizon group
is published. Nowcast = one to two quarters ahead, short = three to five, medium = six
to thirteen.
| target, horizon | B1 | B2 | C3 | D1 | E1 | combination | combination, rolling |
|---|---:|---:|---:|---:|---:|---:|---:|
| Exports volume, nowcast | 1.117 | 1.268 | 1.422 | 1.090 | 1.029 | 0.993 | 1.016 |
| Exports volume, medium | 1.034 | 1.375 | 1.302 | 1.307 | 1.052 | 1.154 | 1.314 |
| Exports value, medium | 1.190 | 1.294 | 1.204 | 1.108 | 1.105 | 1.044 | 1.356 |
| Imports volume, nowcast | 1.143 | 1.103 | 1.216 | 1.064 | 1.049 | 1.068 | 1.012 |
| Imports volume, medium | 0.983 | 1.168 | 1.085 | 1.172 | 1.231 | 1.192 | 0.987 |
| Imports value, short | 1.140 | 1.124 | 1.035 | 1.258 | 1.076 | 1.091 | 0.983 |
| Imports value, medium | 1.007 | 1.059 | 0.894 | 0.993 | 1.056 | 0.934 | 1.031 |

- [MODEL] B3, the threshold error-correction model, is unstable: its medium-horizon
  error for export volume is 6.39 times the benchmark's, and it did not fall back to B2
  at any origin (0 fallbacks).
- [MODEL] Real-time 80% interval coverage of the combination, expanding window, is
  70.7% for export volume at the nowcast horizons and 56.7% at the medium horizons, and
  42.1% for import volume at the medium horizons, so the intervals are too narrow, more
  so further out.

### Head-to-head tests

- [MODEL] The registered tests whose models all exist in round one were run: C3
  against B2, C3 against B3, and B3 against B2, for the four targets and three
  horizon groups (hypotheses `H-0049` to `H-0072` and `H-0181` to `H-0192`, Holm
  correction within each family of twelve). None rejects at 5% after the correction.
  The smallest is C3 against B3 for imports at current prices, medium horizons
  (`H-0072`, one-sided p 0.0052, Holm-adjusted 0.0622). The next smallest are C3
  against B2 for imports at current prices, medium horizons (`H-0060`, p 0.0388, Holm
  0.466) and C3 against B3 for import volume, medium horizons (`H-0069`, p 0.112). No
  test of B3 against B2 comes close (smallest p 0.452, `H-0185`).
- [INTERP] So the threshold version does not improve on the linear error-correction
  model, and machine learning on the linear model's errors does not improve on it
  either after the correction for multiple tests; its closest result is against the
  unstable threshold model.
- [INTERP] The tests of the two sides, of the combination and of the frontier
  methods (H1, H3, H4, H5 and most of H2) wait for round two, when the missing models
  exist; running them now would test combinations other than the registered ones.

## Interpretation

- [INTERP] For now, the most defensible numbers are the benchmark's for exports, and
  where the combination departs from it for imports, the gap between the two is a
  measure of model disagreement rather than a signal.
- [INTERP] With B1's paths for demand and relative prices, the import
  error-correction equation (B2) does worse than the benchmark for import volume in
  every horizon group of the expanding window, while B1 itself is the best single
  model at the medium horizons (see the table above). A better model of domestic
  demand is a candidate for the next round.
- [INTERP] The intervals are the weakest part: coverage far below 80% at medium
  horizons means the uncertainty two to three years out is larger than these bands
  show.

## Data gaps

- Monthly indicators enter only as complete quarters; the ragged edge within a quarter
  is not used yet (it matters most for nowcasts, the A-models' strength).
- Import contents are direct shares from the use tables, not total (Leontief) import
  contents.
- [MODEL] At 1 origin no input-output table was yet published, and import demand used
  unweighted components there. E1's likelihood maximisation did not converge in 7
  rolling-window fits and 0 expanding-window fits, even after a longer second try.
- [MODEL] B1's hyperparameter search (`L-BFGS-B`) stopped on a failed line search at a
  few past origins, once with a prior weight stuck at its bound. It now finishes such
  fits with a derivative-free search (`Powell`) and keeps the better marginal
  likelihood; afterwards 0 expanding-window and 0 rolling-window fits report a failure
  (`settings.b1_opt_failed`). The live forecast's fit was not affected.
- [INTERP] The earlier draft of this note, from the unfixed run, reported one Holm
  rejection (`H-0072`); with the fix it is no longer below the threshold, so that result
  was fragile.
- Only one data vintage is pinned, so the targets' later revisions and Statistics
  Finland's seasonal adjustment leak into the backtest history for every model alike.
- Not built yet: A1, A2, A3, C1, C2 and the B1 variants.
- [INTERP] The Customs values are seasonally adjusted with STL rather than with
  `X-13ARIMA-SEATS`, which `docs/forecasting.md` and `features/seasonal.py` use for
  adjustments we make ourselves (see the amendment in the hypothesis files).

## Sources

- No external sources beyond the pinned data; the design's literature is in
  `notes/2026-12-10-trade-model-literature-review.md`.
