+++
id = "H-1147"
title = "R6 MF-OSV vs B1-CPB-L2 (MASE): export price, nowcast horizons, prospective"
registered = "2026-12-16"
status = "registered"

statement = "MF-OSV (mixed-frequency BVAR with outlier-augmented stochastic volatility) has a lower mean scaled absolute forecast error than B1-CPB-L2 for Finland's export price (FI_EXP_PRICE_SA), steps 1-2 after the last published quarter, in forecasts logged before their target quarters were published"
prediction = "lower loss expected for the challenger; no target singled out (aimed at all four targets)"
series = ['BIS_EER_WEIGHTS_BROAD', 'CHN_UNIDO_IIP_SA_M', 'DEU_UNIDO_IIP_SA_M', 'FIN_UNIDO_IIP_SA_M', 'FI_BIS_EER_M', 'FI_NAIO_USE_BP_IMP_A', 'FI_NAIO_USE_BP_TOTAL_A', 'FI_PRICE_EXPIMP_M', 'FI_QNA_DEMAND_Q', 'FI_QNA_EXP_Q', 'FI_QNA_IMP_Q', 'GBR_UNIDO_IIP_SA_M', 'NLD_UNIDO_IIP_SA_M', 'NOR_UNIDO_IIP_SA_M', 'POL_UNIDO_IIP_SA_M', 'SWE_UNIDO_IIP_SA_M', 'USA_UNIDO_IIP_SA_M', 'WORLD_CPB_WTM_M']
sample = "prospective only: the scored round per origin of forecasts/competition/r6/log.csv (as settings_r5.toml [protocol] scored_round), origins from 2026Q3, steps 1-2, target quarters first released after registration, up to the decision point (the first release of 2028Q3)"
transforms = "FI_EXP_PRICE_SA: as settings_r3.toml [targets]; model inputs as settings_r6.toml [models.MF-OSV]; every transform and hyperparameter fitted or sampled inside each origin's estimation window"
test = "one-sided Diebold-Mariano with HLN correction on the MASE loss over the group's steps; settings forecasting/competition/settings.toml sha256 e2f4c1b4efb464f79e84ec0c14368cb928a9755b2e6e0efc07a77b058fdc478e, forecasting/competition/settings_r4.toml sha256 83fa750d3c2adc585c28972bfa31cda2175f06d1c5193d4524447c21d2b3a8aa, forecasting/competition/settings_r5.toml sha256 1c15fd1e0bd143b93eb5e24389bc03f53cd41005ae1da2cf78039260bf3fa219, forecasting/competition/settings_r6.toml sha256 ae01395321e790943b8fb4389792b01e56a37e926b82db43c028c1985d34b3b1"
decision_rule = "challenger beats incumbent if the Holm-adjusted one-sided p < alpha; the challenger is adopted only by the acceptance rule of settings_r6.toml [scoring] stage2, not by this test"
alpha = 0.05
family = "r6p-mfosv-vs-b1-cpb-l2"

alternatives_considered = "a win can come from the monthly data's ragged edge (only the price indices reach the new quarter at the cut-off), from the outlier-robust volatility after the pandemic, or from the shorter estimation sample; B1-CPB-L2 was chosen on the backtest origins, so stage 1 favours it; with few new quarters stage 2 has little power"
+++

# H-1147: R6 MF-OSV vs B1-CPB-L2 (MASE): export price, nowcast horizons, prospective

## Rationale

Round six (`forecasting/competition/settings_r6.toml`), approved by Tatu on 2026-12-16
(decisions D1-D11 of `docs/design/round6-mf-bvar-bridge-proposal.md`). MF-OSV (mixed-frequency BVAR with outlier-augmented stochastic volatility)
against the baseline B1-CPB-L2 on the four volume and price targets. Family `r6p-mfosv-vs-b1-cpb-l2`
(MASE, stage 2): Holm-adjusted together.

## Data needed

All series listed are pinned in `data/series.toml`. Scoring needs later vintages of `FI_QNA_EXP_Q` and `FI_QNA_IMP_Q`, promoted as they are released.
