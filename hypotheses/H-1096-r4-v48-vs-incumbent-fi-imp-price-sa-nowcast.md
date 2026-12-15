+++
id = "H-1096"
title = "R4 V48 (add serv = log Finland's commercial services exports to the ) vs incumbent: import price, nowcast horizons"
registered = "2026-12-15"
status = "registered"

statement = "The challenger of round-four test V48 (the incumbent with this change: add serv = log Finland's commercial services exports to the world (WTO ITS_CS_QX, FI_WTO_SERV_EXP_Q, sector S, current USD) - log(USD per EUR), seasonally adjusted per origin by robust STL with period 4 fitted on the window's data only; a quarter is used once it is published by the cut-off (release lag in months from the pinned vintage, as data.py)) has a lower mean scaled absolute forecast error than the incumbent for Finland's import price (FI_IMP_PRICE_SA), steps 1-2 after the last published quarter, expanding-window backtest; the incumbent is the model the sequential rule of settings_r4.toml [protocol] gives at this test"
prediction = "aimed at: FI_EXP_VOL_SA; no direction recorded for the other targets"
series = ['BIS_EER_WEIGHTS_BROAD', 'CHN_UNIDO_IIP_SA_M', 'DEU_UNIDO_IIP_SA_M', 'EA_EUROSTAT_EURUSD_M', 'FIN_UNIDO_IIP_SA_M', 'FI_BIS_EER_M', 'FI_NAIO_USE_BP_IMP_A', 'FI_NAIO_USE_BP_TOTAL_A', 'FI_PRICE_EXPIMP_M', 'FI_QNA_DEMAND_Q', 'FI_QNA_EXP_Q', 'FI_QNA_IMP_Q', 'FI_WTO_SERV_EXP_Q', 'GBR_UNIDO_IIP_SA_M', 'NLD_UNIDO_IIP_SA_M', 'NOR_UNIDO_IIP_SA_M', 'POL_UNIDO_IIP_SA_M', 'SWE_UNIDO_IIP_SA_M', 'USA_UNIDO_IIP_SA_M', 'WORLD_CPB_WTM_M', 'WORLD_IMF_COMMODITY_INDEX_M']
sample = "decision origins 2012Q4-2024Q3 with the outcome of steps 1-2 published; the last eight origins are a holdout used by no decision; estimation from the later of 2000Q1 and the first quarter all the model's variables are observed, expanding window; the 40-quarter rolling window is reported as robustness"
transforms = "FI_IMP_PRICE_SA: as settings_r3.toml [targets]; model inputs as settings_r4.toml block 5, test V48; every transform fitted inside each estimation window"
test = "one-sided Diebold-Mariano with HLN correction on mean scaled absolute errors over the group's steps; settings forecasting/competition/settings.toml sha256 e2f4c1b4efb464f79e84ec0c14368cb928a9755b2e6e0efc07a77b058fdc478e, forecasting/competition/settings_r4.toml sha256 83fa750d3c2adc585c28972bfa31cda2175f06d1c5193d4524447c21d2b3a8aa, forecasting/competition/settings_r4_b5.toml sha256 1e194a19f9379f7a8df85abb7542f799f9dab22c844b9119eaf2fd162cb98a73"
decision_rule = "challenger beats incumbent if the Holm-adjusted one-sided p < alpha; the variable is kept or dropped by the acceptance rule of settings_r4.toml [protocol], not by this test"
alpha = 0.05
family = "r4-v48-vs-incumbent"

alternatives_considered = "a win can come from the shorter or longer estimation sample the change implies, from the window (checked by the rolling window), or from revisions in the single pinned vintage; with about fifty sequential tests on the same origins some wins are chance, which the holdout checks"
+++

# H-1096: R4 V48 (add serv = log Finland's commercial services exports to the ) vs incumbent: import price, nowcast horizons

## Rationale

Round four, block 5 (`forecasting/competition/settings_r4.toml`): Tatu asked on
2026-12-15 for every candidate of the BVAR variable long-list to be tested, most valuable
first. Test `V48` (long-list rank 48): add serv = log Finland's commercial services exports to the world (WTO ITS_CS_QX, FI_WTO_SERV_EXP_Q, sector S, current USD) - log(USD per EUR), seasonally adjusted per origin by robust STL with period 4 fitted on the window's data only; a quarter is used once it is published by the cut-off (release lag in months from the pinned vintage, as data.py). Family `r4-v48-vs-incumbent`: this
test's four targets and three horizon groups, Holm-adjusted together.

## Data needed

All series listed are pinned in `data/series.toml`.
