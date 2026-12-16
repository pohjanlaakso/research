+++
id = "H-1132"
title = "R6 MF-OSV vs B1-CPB-L2 (CRPS): import price, nowcast horizons, backtest"
registered = "2026-12-16"
status = "registered"

statement = "MF-OSV (mixed-frequency BVAR with outlier-augmented stochastic volatility) has a lower mean continuous ranked probability score (scaled by the MASE scale) than B1-CPB-L2 for Finland's import price (FI_IMP_PRICE_SA), steps 1-2 after the last published quarter, in the expanding-window backtest"
prediction = "lower loss expected for the challenger; no target singled out (aimed at all four targets)"
series = ['BIS_EER_WEIGHTS_BROAD', 'CHN_UNIDO_IIP_SA_M', 'DEU_UNIDO_IIP_SA_M', 'FIN_UNIDO_IIP_SA_M', 'FI_BIS_EER_M', 'FI_NAIO_USE_BP_IMP_A', 'FI_NAIO_USE_BP_TOTAL_A', 'FI_PRICE_EXPIMP_M', 'FI_QNA_DEMAND_Q', 'FI_QNA_EXP_Q', 'FI_QNA_IMP_Q', 'GBR_UNIDO_IIP_SA_M', 'NLD_UNIDO_IIP_SA_M', 'NOR_UNIDO_IIP_SA_M', 'POL_UNIDO_IIP_SA_M', 'SWE_UNIDO_IIP_SA_M', 'USA_UNIDO_IIP_SA_M', 'WORLD_CPB_WTM_M']
sample = "origins 2012Q4-2026Q2 with the outcome of steps 1-2 published in the pinned vintage; expanding window; the 40-quarter rolling window is reported as robustness; provisional evidence (settings_r6.toml [scoring] stage1, stage1_bias)"
transforms = "FI_IMP_PRICE_SA: as settings_r3.toml [targets]; model inputs as settings_r6.toml [models.MF-OSV]; every transform and hyperparameter fitted or sampled inside each origin's estimation window"
test = "one-sided Diebold-Mariano with HLN correction on the CRPS loss over the group's steps; settings forecasting/competition/settings.toml sha256 e2f4c1b4efb464f79e84ec0c14368cb928a9755b2e6e0efc07a77b058fdc478e, forecasting/competition/settings_r4.toml sha256 83fa750d3c2adc585c28972bfa31cda2175f06d1c5193d4524447c21d2b3a8aa, forecasting/competition/settings_r5.toml sha256 1c15fd1e0bd143b93eb5e24389bc03f53cd41005ae1da2cf78039260bf3fa219, forecasting/competition/settings_r6.toml sha256 ae01395321e790943b8fb4389792b01e56a37e926b82db43c028c1985d34b3b1"
decision_rule = "challenger beats incumbent if the Holm-adjusted one-sided p < alpha; provisional: the outcome rule of settings_r6.toml [scoring] stage1_outcome makes the challenger a candidate only"
alpha = 0.05
family = "r6-mfosv-crps-vs-b1-cpb-l2"

alternatives_considered = "a win can come from the monthly data's ragged edge (only the price indices reach the new quarter at the cut-off), from the outlier-robust volatility after the pandemic, or from the shorter estimation sample; B1-CPB-L2 was chosen on the backtest origins, so stage 1 favours it; with few new quarters stage 2 has little power"
+++

# H-1132: R6 MF-OSV vs B1-CPB-L2 (CRPS): import price, nowcast horizons, backtest

## Rationale

Round six (`forecasting/competition/settings_r6.toml`), approved by Tatu on 2026-12-16
(decisions D1-D11 of `docs/design/round6-mf-bvar-bridge-proposal.md`). MF-OSV (mixed-frequency BVAR with outlier-augmented stochastic volatility)
against the baseline B1-CPB-L2 on the four volume and price targets. Family `r6-mfosv-crps-vs-b1-cpb-l2`
(CRPS, stage 1): Holm-adjusted together.

## Data needed

All series listed are pinned in `data/series.toml`.
