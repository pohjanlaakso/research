+++
id = "H-1601"
title = "R7 B1-CPB-L2-CONF vs B1-CPB-L2: import volume, nowcast horizons, backtest"
registered = "2026-12-31"
status = "registered"

statement = "B1-CPB-L2-CONF (B1-CPB-L2 plus the 12-month change in German and Dutch industrial confidence) has a lower mean scaled absolute forecast error than B1-CPB-L2 for Finland's import volume (FI_IMP_VOL_SA), steps 1-2 after the last published quarter, in the expanding-window backtest"
prediction = "lower loss expected for the challenger, because partner-country industry leads Finland's imports through export production and shared cycles"
series = ['BIS_EER_WEIGHTS_BROAD', 'CHN_UNIDO_IIP_SA_M', 'DEU_UNIDO_IIP_SA_M', 'FIN_UNIDO_IIP_SA_M', 'FI_BIS_EER_M', 'FI_NAIO_USE_BP_IMP_A', 'FI_NAIO_USE_BP_TOTAL_A', 'FI_QNA_DEMAND_Q', 'FI_QNA_EXP_Q', 'FI_QNA_IMP_Q', 'GBR_UNIDO_IIP_SA_M', 'NLD_UNIDO_IIP_SA_M', 'NOR_UNIDO_IIP_SA_M', 'PARTNERS_EUROSTAT_BS_INDUSTRY_M', 'POL_UNIDO_IIP_SA_M', 'SWE_UNIDO_IIP_SA_M', 'USA_UNIDO_IIP_SA_M', 'WORLD_CPB_WTM_M']
sample = "origins 2012Q4-2026Q2 with the outcomes of steps 1-2 published in the pinned vintage; expanding window; the rolling 40-quarter window and the sample without 2020Q1-2022Q4 are reported; the signal was chosen on these origins, so this is not independent evidence"
transforms = "FI_IMP_VOL_SA: as settings_r3.toml [targets]; signal and models as settings_r7.toml [signal] and [models.B1-CPB-L2-CONF]; everything fitted inside each origin's estimation window"
test = "one-sided Diebold-Mariano with HLN correction on the MASE loss over the group's steps; settings forecasting/competition/settings.toml sha256 e2f4c1b4efb464f79e84ec0c14368cb928a9755b2e6e0efc07a77b058fdc478e, forecasting/competition/settings_r3.toml sha256 05788dea1c584222387d8fdc783154badaa309148615dd640bcc2e1944ba0da5, forecasting/competition/settings_r3b.toml sha256 6cacb05339f9f15337a74fba7972a8d8fc50ad2db137e54b59e8bca26f1b1481, forecasting/competition/settings_r7.toml sha256 e4f10115e17be72571f394b59edd183ead7594417afa9a9a4c581f530e5c101b"
decision_rule = "challenger beats incumbent if the Holm-adjusted one-sided p < alpha; the outcome rule of settings_r7.toml [scoring] stage1_outcome can make it a candidate only"
alpha = 0.05
family = "r7-conf-vs-b1-cpb-l2"

alternatives_considered = "chance, since the signal was picked after an exploratory comparison of several; the 2020-2022 swings alone; the direct-regression form rather than the signal (the reported model DR separates the two); revisions, which the backtest ignores"
+++

# H-1601: R7 B1-CPB-L2-CONF vs B1-CPB-L2: import volume, nowcast horizons, backtest

## Rationale

Round seven (`forecasting/competition/settings_r7.toml`). The idea is to use the trend in a
fundamental, its 12-month change, instead of its level. An exploratory test outside this
repository suggested it for import volumes. That test covered the backtest origins, so the
backtest (stage 1) is descriptive and only the prospective stage 2 can confirm the signal.
Family `r7-conf-vs-b1-cpb-l2`: 4 tests, Holm-adjusted together.

## Data needed

All series listed are pinned in `data/series.toml`.
