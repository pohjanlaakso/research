---
title: "Competing models, round one: forecast of Finland's exports and imports"
question: What do the first competing models (Bayesian VAR, error-correction equations, threshold error correction, machine learning on their errors, regularised regressions) forecast for Finland's quarterly exports and imports to the end of 2029, and do any of them beat the univariate benchmark?
author: Claude (requested by Tatu)
created: 2026-12-11
status: draft
series: [FI_QNA_EXP_Q, FI_QNA_IMP_Q, FI_QNA_DEMAND_Q, FI_TULLI_SITC1_HIST_M, FI_TULLI_SITC1_M, FI_PRICE_EXPIMP_M, WORLD_CPB_WTM_M, FIN_UNIDO_IIP_SA_M, DEU_UNIDO_IIP_SA_M, SWE_UNIDO_IIP_SA_M, USA_UNIDO_IIP_SA_M, NLD_UNIDO_IIP_SA_M, CHN_UNIDO_IIP_SA_M, NOR_UNIDO_IIP_SA_M, POL_UNIDO_IIP_SA_M, GBR_UNIDO_IIP_SA_M, FI_BIS_EER_M, BIS_EER_WEIGHTS_BROAD, FI_NAIO_USE_BP_IMP_A, FI_NAIO_USE_BP_TOTAL_A]
results: []
---

> Retired on 2026-12-15 at Tatu's decision: superseded by the report page (forecasts/competition/r1_page.py). Kept for the record; no longer a checked research note.

# Competing models, round one: forecast of Finland's exports and imports

## Question

What do the first competing models forecast for Finland's quarterly exports and
imports to the end of the forecast horizon, and do any of them beat the univariate
benchmark?

**Short answer.** [INTERP] Only at the margin.

- [MODEL] In the expanding-window backtest two round-one models have smaller errors
  than the univariate benchmark ensemble for exports: E1 (unobserved components) for
  export volume one to two quarters ahead and for exports at current prices one to five
  quarters ahead, and B1 for export volume six to thirteen quarters ahead, where it
  matches the benchmark only to the third decimal (ratio 1.000 in the table below).
  Every margin is a few per cent at most. The real-time combination has smaller errors
  than the benchmark in two of the twelve target and horizon groups: export volume one
  to two quarters ahead and imports at current prices six to thirteen quarters ahead.
  No significance test against the benchmark is run in this round.
- [MODEL] The forecast is therefore mostly the benchmark, with E1 at the first
  horizons for exports and, for imports, the models that did better than the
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
  filter; the cycle's period and damping are chosen on a fixed grid by profile
  likelihood, the variances by maximum likelihood). Code: `forecasting/competition/`.
- [MODEL] The error-correction models (B2, B3, C3) take the future paths of their
  drivers (foreign demand and the real exchange rate for exports, import-weighted
  demand and relative import prices for imports) from B1's posterior draws: each
  equation is iterated along every kept draw and the forecast is the median path. For
  this the two import drivers were added to B1. The monthly Customs values enter the
  models after our own seasonal adjustment, robust STL fitted at every origin on that
  origin's own window.
- [MODEL] Backtest: every quarterly origin in the registered range that has a published outcome, each model
  re-estimated at every origin on data published by that origin's cut-off only, for 13
  quarters ahead. Expanding window is the headline. A rolling window of 40 quarters is
  the robustness check; in it every estimate, the seasonal adjustment and the error
  scale use the window's data only. A test replaces all data after the cut-off with
  random numbers and requires every model's forecast to stay the same
  (`tests/test_competition_leakage.py`).
- [MODEL] Combination, chosen in real time: at each origin and horizon a model enters
  if its past error at that horizon (outcomes published by then, at least 8 of them)
  is below the benchmark's; if none does, the combination is the benchmark. Until a
  horizon has 8 past errors, every model is a member. Members are averaged with equal
  weights. The 80% intervals are quantiles of the combination's
  own past errors at that horizon.
- [MODEL] Figures are written by `forecasts/competition/r1_expanding.py` and
  `forecasts/competition/r1_rolling.py` and recompute in CI. The quarterly levels with
  their intervals are in `forecasts/competition/expanding_final.csv`.

### Changes to the registration, flagged for review

- [OBS] Five amendments are recorded in `settings.toml` (see its comments marked
  "Amended") and in the `[[amendments]]` entries of every hypothesis file (the
  first entry there covers the first two changes). Four were made before the
  results above were final: import drivers from B1 and STL for the
  Customs values (both chosen by Tatu after the code review), the empirical interval
  method (the registered linear pool needs a predictive density from every member, and
  only B1 has one so far), and E1 as a standard competitor (approved by Tatu).
- [OBS] The fifth was made after the first results and approved by Tatu: E1's cycle period and damping are chosen on a fixed grid by profile
  likelihood instead of by a free search, whose result depended on the CPU. The
  variances are still maximum likelihood at each grid point.
- [OBS] The interval method is still flagged for Tatu's review (`settings.toml` `[combination]`).

### Forecast, annual growth

[MODEL] Combination, growth of the annual mean, %. For 2026 three quarters are
observed and only 2026Q4 is forecast.
| target | 2026 | 2027 | 2028 | 2029 |
|---|---:|---:|---:|---:|
| Exports, volume | 4.22 | 1.88 | 3.09 | 2.41 |
| Exports, current prices | 11.09 | 3.65 | 3.06 | 4.03 |
| Imports, volume | 9.75 | 6.66 | 3.63 | 2.04 |
| Imports, current prices | 15.35 | 11.26 | 0.80 | -2.81 |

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
| B1 | 9.49 | 4.56 | 1.34 | 1.60 |
| B2 | 9.62 | 4.55 | -0.08 | 1.55 |
| C3 | 10.88 | 8.08 | 1.17 | 1.66 |
| D1 | 9.51 | 2.91 | -0.67 | 1.72 |
| D2 | 9.58 | 4.66 | 1.25 | -0.99 |
| E1 | 9.64 | 6.09 | 3.49 | 3.49 |

[MODEL] Single models, imports, current prices.
| model | 2026 | 2027 | 2028 | 2029 |
|---|---:|---:|---:|---:|
| B1 | 15.22 | 8.44 | 2.63 | 2.42 |
| B2 | 15.34 | 8.65 | 0.86 | 2.34 |
| C3 | 16.69 | 12.28 | 2.13 | 2.45 |
| D1 | 15.00 | 6.24 | -2.42 | 2.86 |
| D2 | 15.09 | 7.45 | 1.58 | -1.84 |
| E1 | 15.35 | 7.34 | -1.35 | 4.29 |

- [MODEL] The set of members changes from one horizon to the next. For import volume
  the combination is the benchmark up to five quarters ahead, C3 alone six to eight
  quarters ahead and the benchmark again from nine quarters. For imports at current
  prices it starts with E1, is the benchmark two to four quarters ahead and then mixes
  C3, D1, D2, D3 and E1 (`forecasts/competition/expanding_final.csv`).
- [INTERP] The import paths are uneven (import volume growth slows from 2028 to 2029,
  and imports at current prices fall in 2029). The unevenness most likely
  reflects the registered combination rule rather than a view about the economy: the
  path is a sequence of separate horizon forecasts, not one coherent scenario.

### Backtest: accuracy relative to the benchmark

[MODEL] Mean scaled absolute error relative to the benchmark (below 1 = better than
the benchmark), expanding window, on the origins where every step of the horizon group
is published. Nowcast = one to two quarters ahead, short = three to five, medium = six
to thirteen.
| target, horizon | B1 | B2 | C3 | D1 | E1 | combination | combination, rolling |
|---|---:|---:|---:|---:|---:|---:|---:|
| Exports volume, nowcast | 1.094 | 1.248 | 1.366 | 1.090 | 0.993 | 0.992 | 1.018 |
| Exports volume, medium | 1.000 | 1.320 | 1.235 | 1.307 | 1.035 | 1.140 | 1.319 |
| Exports value, medium | 1.221 | 1.299 | 1.224 | 1.108 | 1.042 | 1.087 | 1.372 |
| Imports volume, nowcast | 1.107 | 1.086 | 1.225 | 1.064 | 1.040 | 1.058 | 1.000 |
| Imports volume, medium | 1.025 | 1.236 | 1.150 | 1.172 | 1.124 | 1.145 | 0.974 |
| Imports value, short | 1.126 | 1.119 | 1.020 | 1.258 | 1.076 | 1.121 | 0.985 |
| Imports value, medium | 1.074 | 1.131 | 0.963 | 0.993 | 0.972 | 0.975 | 1.007 |

- [MODEL] B3, the threshold error-correction model, is unstable: its medium-horizon
  error for export volume is 6.30 times the benchmark's, and it did not fall back to B2
  at any origin (0 fallbacks).
- [MODEL] Real-time 80% interval coverage of the combination, expanding window, is
  57.1% for export volume and 42.9% for import volume at the medium horizons (closer
  to the nominal level at the nowcast horizons), so the intervals are too narrow, more
  so further out.

### Head-to-head tests

- [MODEL] The registered tests whose models all exist in round one were run: C3
  against B2, C3 against B3, and B3 against B2, for the four targets and three
  horizon groups (hypotheses `H-0049` to `H-0072` and `H-0181` to `H-0192`, Holm
  correction within each family of twelve). None rejects at 5% after the correction.
  The smallest is C3 against B3 for imports at current prices, medium horizons
  (`H-0072`, one-sided p 0.0057, Holm-adjusted 0.0685). The next smallest are C3
  against B2 for imports at current prices, medium horizons (`H-0060`, p 0.0357, Holm
  0.428) and C3 against B3 for import volume, medium horizons (`H-0069`, p 0.0693). No
  test of B3 against B2 comes close (smallest p 0.545, `H-0185`).
- [INTERP] So the threshold version does not improve on the linear error-correction
  model, and machine learning on the linear model's errors does not improve on it
  either after the correction for multiple tests; its closest result is against the
  unstable threshold model.
- [INTERP] The tests of the two sides, of the combination and of the frontier
  methods (H1, H3, H4, H5 and most of H2) wait for round two, when the missing models
  exist; running them now would test combinations other than the registered ones.

## Interpretation

- [INTERP] For now, the most defensible numbers are the benchmark's for exports, with
  E1's small edge at the first horizons. For export volume the combination departs from
  the benchmark at three horizons (E1 in 2026Q4 and 2027Q1, B1 in 2029Q1); for exports
  at current prices the first quarter mixes B1, D2, D3 and E1 and the next five are E1.
  Where the combination departs from the benchmark, the gap between the two is mostly a
  measure of model disagreement rather than a signal.
- [INTERP] With B1's paths for demand and relative prices, the import
  error-correction equation (B2) does worse than the benchmark for import volume in
  every horizon group of the expanding window, while B1 itself is the best single
  model for import volume at the medium horizons (see the table above). A better model of domestic
  demand is a candidate for the next round.
- [INTERP] The intervals are the weakest part: coverage far below 80% at medium
  horizons means the uncertainty two to three years out is larger than these bands
  show.

## Data gaps

- [MODEL] Monthly indicators enter only as complete quarters; the ragged edge within a
  quarter is not used yet.
- [INTERP] The ragged edge matters most for nowcasts, which is where the A-models are
  meant to help.
- [MODEL] Import contents are direct shares from the use tables, not total (Leontief)
  import contents.
- [MODEL] At 1 origin no input-output table was yet published, and import demand used
  unweighted components there. At the chosen grid point E1's variance estimation did
  not report convergence in 10 rolling-window fits and 4 expanding-window fits.
- [MODEL] B1's marginal likelihood is computed with a QR decomposition, and its
  hyperparameter search (`L-BFGS-B`) uses a finite-difference step well above the
  objective's rounding noise, so that the fit is the same on different machines (a
  test checks the objective's smoothness). When the search still ends on a failed line
  search, it is finished with a derivative-free search (`Powell`) and the better
  marginal likelihood is kept; in this run 0 expanding-window and 1 rolling-window fits
  report a failure (`settings.b1_opt_failed`).
- [OBS] Not every figure reruns to the same value on another machine. GitHub's
  runners rerun the backtest in the `verify` job on this branch. In CI run
  `48871796822`, C3, the combination figures that include C3, some counts derived from
  them, the count of failed B1 searches and one B2 growth rate close to zero differ
  from the recorded values by more than the recorded tolerance. In CI run
  `48883961058`, C3, E1, the combination figures that include either,
  the derived counts and the E1 non-convergence count differ, while the B1 search
  count and the B2 figures rerun to within it. In both runs the other B1, B2 and B3
  figures, the D models and the benchmark rerun to within it. Both runs' complete
  mismatch lists are quoted in `forecasts/competition/ci_recompute_runs.md` (saved CI output); a figure not
  listed there reran to within the tolerance.
- [MODEL] Both runs used the earlier E1, estimated by a free likelihood maximisation.
  E1 now chooses the cycle's period and damping on a grid, and a shifted copy of a
  series gives the same fit and the same forecasts after removing the shift
  (`forecasts/competition/e1_shift_check.txt`). The fit runs on the series minus its
  first value, so this mainly shows that the centring works.
- [OBS] CI run `48957459785` is the first with the grid. Its mismatch list (saved in
  the same file) names C3, the combination figures that include C3, counts derived
  from them, the count of failed B1 searches and the same B2 growth rate close to
  zero, and no E1 figure.
- [OBS] GitHub's runners installed newer numerical libraries than the machine that
  recorded the figures (NumPy, pandas and Python versions differed). Rerun here with
  GitHub's library versions, the backtest gave GitHub's values for the two figures
  compared, one C3 error ratio and the count of failed B1 searches
  (`forecasts/competition/library_version_check.md`).
- [MODEL] The libraries are now pinned in `requirements.txt`, every figure in this note
  was recomputed with the pinned versions, and the recompute tolerance for model
  figures is four decimals (relative), as Tatu set.
- [INTERP] So the earlier C3 mismatches most likely came from the library versions,
  not from C3 itself; the next CI run with the pinned versions will show it. For the earlier E1 it was most likely that the likelihood has several local
  optima and the optimiser's path depended on the CPU.
- [OBS] Only one data vintage is pinned per series (`data/series.toml`), so every
  origin of the backtest sees the history as it stands in that vintage, not as it was
  first published.
- [INTERP] That gives every model the same revised history, so it should not favour
  one model over another, but it makes the backtest errors smaller than real-time ones
  would likely be.
- [MODEL] Not built yet: A1, A2, A3, C1, C2 and the B1 variants.
- [MODEL] The Customs values are seasonally adjusted with STL rather than with
  `X-13ARIMA-SEATS`, which `docs/forecasting.md` and `features/seasonal.py` use for
  adjustments we make ourselves (see the amendment in the hypothesis files).

## Sources

- No external sources beyond the pinned data; the design's literature is in
  `notes/2026-12-10-trade-model-literature-review.md`.
