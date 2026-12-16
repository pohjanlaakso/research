---
title: "Round six: mixed-frequency BVAR with fat tails and bridge equations"
question: "Does a mixed-frequency BVAR with outlier-augmented stochastic volatility (MF-OSV), or a pool of bridge equations (A1), forecast Finland's export and import volumes and prices better than the baseline B1-CPB-L2?"
author: Claude (claude-opus-5-5) for Tatu
created: 2026-12-16
status: draft
series: [FI_QNA_EXP_Q, FI_QNA_IMP_Q, FI_PRICE_EXPIMP_M, WORLD_CPB_WTM_M, FIN_UNIDO_IIP_SA_M, FI_BIS_EER_M, FI_TULLI_SITC1_M]
results: [comp.r6.r6-mfosv-vs-b1-cpb-l2.FI_EXP_PRICE_SA.nowcast.ratio, comp.r6.r6-mfosv-vs-b1-cpb-l2.FI_IMP_PRICE_SA.nowcast.ratio, comp.r6.r6-mfosv-vs-b1-cpb-l2.FI_IMP_PRICE_SA.nowcast.p_holm, comp.r6.r6-mfosv-vs-b1-cpb-l2.FI_EXP_VOL_SA.short.ratio, comp.r6.r6-mfosv-vs-b1-cpb-l2.FI_EXP_VOL_SA.medium.ratio, comp.r6.MF-OSV.stage1.wins, comp.r6.MF-OSV.stage1.candidate, comp.r6.r6-a1-vs-b1-cpb-l2.FI_EXP_PRICE_SA.nowcast.ratio, comp.r6.r6-a1-vs-b1-cpb-l2.FI_IMP_PRICE_SA.nowcast.ratio, comp.r6.r6-a1-vs-b1-cpb-l2.FI_EXP_PRICE_SA.nowcast.p_holm, comp.r6.r6-a1-vs-b1-cpb-l2.FI_EXP_VOL_SA.short.ratio, comp.r6.A1.stage1.wins, comp.r6.A1.stage1.candidate, comp.r6.reported.MF-OSV_vs_Q-OSV.expanding.FI_IMP_PRICE_SA.nowcast.ratio, comp.r6.reported.Q-OSV_vs_B1-CPB-L2.expanding.FI_EXP_VOL_SA.medium.ratio, comp.r6.coverage.B1-CPB-L2.FI_IMP_PRICE_SA.nowcast, comp.r6.coverage.MF-OSV.FI_IMP_PRICE_SA.nowcast, comp.r6.diag.MF-OSV.expanding.lambda_ess_min]
---

# Round six: mixed-frequency BVAR with fat tails and bridge equations

## Question

Does a mixed-frequency BVAR with outlier-augmented stochastic volatility (MF-OSV), or a
pool of bridge equations (A1), forecast Finland's export and import volumes and prices
better than the baseline B1-CPB-L2? Specifications, priors and tests were approved by Tatu
and registered before any model was run (`forecasting/competition/settings_r6.toml`,
the round-six hypotheses in `hypotheses/`). This note reports the first stage (the backtest), which is
provisional by design; the second stage scores new quarters as they are released.

## Data

- [OBS] Targets: export and import volumes and implicit deflators from the quarterly
  national accounts (`FI_QNA_EXP_Q`, `FI_QNA_IMP_Q`), as published in the pinned vintage.
- [OBS] Monthly inputs: export and import price indices (`FI_PRICE_EXPIMP_M`), CPB world
  trade and regional import volumes (`WORLD_CPB_WTM_M`), Finnish industrial production,
  the real effective exchange rate and, for A1, Customs trade values.

## Method

- [MODEL] MF-OSV: a monthly VAR with six lags in log levels; the quarterly series are
  latent months averaged to the published quarters; shocks have random-walk stochastic
  volatility with occasional outliers; Minnesota and long-run priors with sampled
  hyperparameters. Q-OSV is the same shock model on the baseline's quarterly data, run
  only to split MF-OSV's result into a monthly part and a fat-tail part.
- [MODEL] A1: equal-weight pool of every one- and two-indicator bridge equation per
  target, with an auxiliary monthly BVAR filling unpublished months.
- [MODEL] Scoring: mean scaled absolute error and CRPS relative to B1-CPB-L2 (a ratio
  below one favours the challenger), one-sided Diebold-Mariano tests with the HLN
  correction, Holm-adjusted within each registered family. Expanding window; the registered
  origins run to 2026Q3, and the scored ones are 2012Q4 to 2026Q2, the last origin with a
  published outcome. The full tables are in `forecasts/competition/r6/summary.md`.

## Results

- [MODEL] MF-OSV has lower errors than the baseline on price nowcasts: its error ratio is
  0.83 for the export price and 0.79 for the import price. No cell is significant after Holm (the best,
  the import price nowcast, has an adjusted p of 0.099), so it has 0 registered wins and
  is not a first-stage candidate.
- [MODEL] MF-OSV is worse on volumes, increasingly so with the horizon: the export volume
  ratio is 1.16 at short and 1.22 at medium horizons.
- [MODEL] Most of the price gain comes from the monthly part: against Q-OSV, MF-OSV's
  import price nowcast ratio is 0.76. The fat-tail part alone does not improve volume point
  forecasts (for example, Q-OSV's export volume medium ratio against the baseline is 1.12;
  its price ratios are mixed, see the summary file).
- [MODEL] For the import price nowcast, MF-OSV's interval is closer to its nominal level
  than the baseline's: it covers 0.83 of outcomes for MF-OSV against 0.69 for the baseline.
  This does not hold for every price cell (see the coverage table in the summary file). Band widths were not computed, so this does not separate the monthly part
  from the fat-tail part.
- [MODEL] A1 beats the baseline on both price nowcasts with Holm-significant results
  (ratios 0.71 for the export price and 0.68 for the import price, adjusted p 0.025), so
  it has 2 registered wins. It is not a candidate under the registered rule, because its
  export volume short-horizon ratio of 1.17 is above the veto of 1.05.

## Interpretation

- [INTERP] Both new models gain where the round-six proposal expected them to: on the two
  price nowcasts. In our pinned data vintages, the release-lag table computed by
  `forecasts/competition/r6/release_lags.py` (output in `release_lags.txt`) shows that of
  the monthly inputs only the price indices reach a month of the new quarter at our
  cut-off; the other monthly inputs end in or before the last published quarter. This is
  what the pinned data show, not a claim about the agencies' release calendars. Neither helps
  volumes, and both hurt volumes beyond the nowcast.
- [INTERP] A practical reading for Tatu to decide on: use A1 (or MF-OSV) for the two
  price nowcasts and keep B1-CPB-L2 for volumes and longer horizons. That combination was
  not registered, so it would need its own registration and scoring on new quarters.
- [MODEL] The overall prior tightness mixes slowly in the MF-OSV sampler: its smallest
  effective sample size over origins is 4 draws.
- [INTERP] Caveat on MF-OSV: because of that slow mixing, its forecasts carry extra
  Monte Carlo noise. A longer chain or a better hyperparameter step could change MF-OSV's
  volume results somewhat; the price gains are large enough that this seems unlikely to
  reverse them.

## Limitations

- [INTERP] The backtest origins were used to choose the baseline, which favours it; the second
  stage (new quarters) decides, and it will have little power for some time.
- [INTERP] Re-forecasting MF-OSV one and two months after the cut-off made volume
  forecasts worse rather than better in almost every cell (tables in the summary file). My
  reading, which I have not tested, is that this may reflect misspecification of how the
  monthly indicators relate to the latent monthly volumes; it is worth investigating
  before relying on MF-OSV at a monthly forecast cadence.
