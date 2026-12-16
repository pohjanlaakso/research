+++
id = "H-0721"
title = "R3 B1-ALL (terms of trade, CPB foreign demand, ECB variables and the prior for the long run together) vs B1: export price, nowcast horizons"
registered = "2026-12-15"
status = "registered"

statement = "B1-ALL (terms of trade, CPB foreign demand, ECB variables and the prior for the long run together) has a lower mean scaled absolute forecast error than B1 (Bayesian VAR) for Finland's export price (FI_EXP_PRICE_SA), steps 1-2 after the last published quarter, expanding-window backtest"
prediction = "no direction recorded before testing"
series = ['BIS_EER_WEIGHTS_BROAD', 'CHN_UNIDO_IIP_SA_M', 'DEU_UNIDO_IIP_SA_M', 'EA_EUROSTAT_EURUSD_M', 'FIN_UNIDO_IIP_SA_M', 'FI_BIS_EER_M', 'FI_NAIO_USE_BP_IMP_A', 'FI_NAIO_USE_BP_TOTAL_A', 'FI_QNA_DEMAND_Q', 'FI_QNA_EXP_Q', 'FI_QNA_IMP_Q', 'GBR_UNIDO_IIP_SA_M', 'NLD_UNIDO_IIP_SA_M', 'NOR_UNIDO_IIP_SA_M', 'POL_UNIDO_IIP_SA_M', 'SWE_UNIDO_IIP_SA_M', 'USA_UNIDO_IIP_SA_M', 'WORLD_CPB_WTM_M']
sample = "origins 2012Q4-2026Q2 with every outcome of steps 1-2 published; estimation as set for each model in forecasting/competition/settings_r3.toml, expanding window; the 40-quarter rolling window is reported as robustness, not used in the decision"
transforms = "FI_EXP_PRICE_SA: log implicit deflator of exports of goods and services: log(P6K at current prices) - log(P6K at reference-year prices), both seasonally adjusted as published (FI_QNA_EXP_Q, contents kausitcp and kausitvv2015); B1's variable x_p; model inputs as in forecasting/competition/settings_r3.toml; every transform fitted inside each estimation window"
test = "one-sided Diebold-Mariano with HLN correction on mean scaled absolute errors over the group's steps, settings in forecasting/competition/settings.toml sha256 e2f4c1b4efb464f79e84ec0c14368cb928a9755b2e6e0efc07a77b058fdc478e and forecasting/competition/settings_r3.toml sha256 05788dea1c584222387d8fdc783154badaa309148615dd640bcc2e1944ba0da5"
decision_rule = "challenger beats incumbent if the Holm-adjusted one-sided p < alpha"
alpha = 0.05
family = "r3-b1-all-vs-b1"

alternatives_considered = "a win can come from the window (checked by the rolling-window result), from revisions in the single pinned vintage, or, for variants estimated from 2000Q1, from the shorter sample alone"
+++

# H-0721: R3 B1-ALL (terms of trade, CPB foreign demand, ECB variables and the prior for the long run together) vs B1: export price, nowcast horizons

## Rationale

Round three (`forecasting/competition/settings_r3.toml`), approved by Tatu on 2026-12-15:
improve B1 before other models. Challenger: B1-ALL (terms of trade, CPB foreign demand, ECB variables and the prior for the long run together). Incumbent: B1 (Bayesian VAR).
Family `r3-b1-all-vs-b1`: this comparison for the round's targets and the three horizon groups,
Holm-adjusted together.

## Data needed

All series listed are pinned in `data/series.toml`.
