+++
id = "H-0733"
title = "R3b B1-CPB-EXT (B1-CPB with the ECB trade-equation price and cost variables) vs B1-CPB: export price, nowcast horizons"
registered = "2026-12-15"
status = "registered"

statement = "B1-CPB-EXT (B1-CPB with the ECB trade-equation price and cost variables) has a lower mean scaled absolute forecast error than B1-CPB (B1 with BIS-weighted CPB regional import volumes as foreign demand) for Finland's export price (FI_EXP_PRICE_SA), steps 1-2 after the last published quarter, expanding-window backtest"
prediction = "no direction recorded before testing"
series = ['BIS_EER_WEIGHTS_BROAD', 'CHN_UNIDO_IIP_SA_M', 'DEU_UNIDO_IIP_SA_M', 'EA_EUROSTAT_EURUSD_M', 'FIN_UNIDO_IIP_SA_M', 'FI_BIS_EER_M', 'FI_NAIO_USE_BP_IMP_A', 'FI_NAIO_USE_BP_TOTAL_A', 'FI_QNA_DEMAND_Q', 'FI_QNA_EXP_Q', 'FI_QNA_IMP_Q', 'GBR_UNIDO_IIP_SA_M', 'NLD_UNIDO_IIP_SA_M', 'NOR_UNIDO_IIP_SA_M', 'POL_UNIDO_IIP_SA_M', 'SWE_UNIDO_IIP_SA_M', 'USA_UNIDO_IIP_SA_M', 'WORLD_CPB_WTM_M']
sample = "origins 2012Q4-2026Q2 with every outcome of steps 1-2 published; estimation as set for each model in forecasting/competition/settings_r3.toml and settings_r3b.toml, expanding window; the 40-quarter rolling window is reported as robustness, not used in the decision"
transforms = "FI_EXP_PRICE_SA: log implicit deflator of exports of goods and services: log(P6K at current prices) - log(P6K at reference-year prices), both seasonally adjusted as published (FI_QNA_EXP_Q, contents kausitcp and kausitvv2015); B1's variable x_p; model inputs as in forecasting/competition/settings_r3.toml and settings_r3b.toml; every transform fitted inside each estimation window"
test = "one-sided Diebold-Mariano with HLN correction on mean scaled absolute errors over the group's steps, settings in forecasting/competition/settings.toml sha256 e2f4c1b4efb464f79e84ec0c14368cb928a9755b2e6e0efc07a77b058fdc478e, forecasting/competition/settings_r3.toml sha256 05788dea1c584222387d8fdc783154badaa309148615dd640bcc2e1944ba0da5 and forecasting/competition/settings_r3b.toml sha256 6cacb05339f9f15337a74fba7972a8d8fc50ad2db137e54b59e8bca26f1b1481"
decision_rule = "challenger beats incumbent if the Holm-adjusted one-sided p < alpha"
alpha = 0.05
family = "r3b-b1-cpb-ext-vs-b1-cpb"

alternatives_considered = "a win can come from the window (checked by the rolling-window result) or from revisions in the single pinned vintage"
+++

# H-0733: R3b B1-CPB-EXT (B1-CPB with the ECB trade-equation price and cost variables) vs B1-CPB: export price, nowcast horizons

## Rationale

Round three, step b (`forecasting/competition/settings_r3b.toml`): Tatu made B1-CPB the
baseline for further tuning on 2026-12-15 and asked for two lags on top. Challenger:
B1-CPB-EXT (B1-CPB with the ECB trade-equation price and cost variables). Incumbent: B1-CPB (B1 with BIS-weighted CPB regional import volumes as foreign demand). Family `r3b-b1-cpb-ext-vs-b1-cpb`: this comparison for the round's
targets and the three horizon groups, Holm-adjusted together.

## Data needed

All series listed are pinned in `data/series.toml`.
