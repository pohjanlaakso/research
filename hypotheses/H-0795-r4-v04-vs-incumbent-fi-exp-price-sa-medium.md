+++
id = "H-0795"
title = "R4 V04 (swap the foreign-demand weights: fdem_dest = log( sum_r v_r ) vs incumbent: export price, medium horizons"
registered = "2026-12-15"
status = "registered"

statement = "The challenger of round-four test V04 (the incumbent with this change: swap the foreign-demand weights: fdem_dest = log( sum_r v_r * M_r,t / 100 ), v_r = Finland's goods exports to the members of CPB region r (IMF IMTS, FI_IMF_IMTS_EXP_BY_PARTNER_A, XG_FOB_USD by counterpart) as a share of its exports to all mapped partners, from the latest year y with y + 2 <= the origin's year (the BIS publication lag); regions and M_r as settings_r3.toml [models.B1-CPB]) has a lower mean scaled absolute forecast error than the incumbent for Finland's export price (FI_EXP_PRICE_SA), steps 6-13 after the last published quarter, expanding-window backtest; the incumbent is the model the sequential rule of settings_r4.toml [protocol] gives at this test"
prediction = "aimed at: FI_EXP_VOL_SA; no direction recorded for the other targets"
series = ['BIS_EER_WEIGHTS_BROAD', 'CHN_UNIDO_IIP_SA_M', 'DEU_UNIDO_IIP_SA_M', 'FIN_UNIDO_IIP_SA_M', 'FI_BIS_EER_M', 'FI_IMF_IMTS_EXP_BY_PARTNER_A', 'FI_NAIO_USE_BP_IMP_A', 'FI_NAIO_USE_BP_TOTAL_A', 'FI_QNA_DEMAND_Q', 'FI_QNA_EXP_Q', 'FI_QNA_IMP_Q', 'GBR_UNIDO_IIP_SA_M', 'NLD_UNIDO_IIP_SA_M', 'NOR_UNIDO_IIP_SA_M', 'POL_UNIDO_IIP_SA_M', 'SWE_UNIDO_IIP_SA_M', 'USA_UNIDO_IIP_SA_M', 'WORLD_CPB_WTM_M']
sample = "decision origins 2012Q4-2024Q3 with the outcome of steps 6-13 published; the last eight origins are a holdout used by no decision; estimation from the later of 2000Q1 and the first quarter all the model's variables are observed, expanding window; the 40-quarter rolling window is reported as robustness"
transforms = "FI_EXP_PRICE_SA: as settings_r3.toml [targets]; model inputs as settings_r4.toml block 1, test V04; every transform fitted inside each estimation window"
test = "one-sided Diebold-Mariano with HLN correction on mean scaled absolute errors over the group's steps; settings forecasting/competition/settings.toml sha256 e2f4c1b4efb464f79e84ec0c14368cb928a9755b2e6e0efc07a77b058fdc478e, forecasting/competition/settings_r4.toml sha256 83fa750d3c2adc585c28972bfa31cda2175f06d1c5193d4524447c21d2b3a8aa"
decision_rule = "challenger beats incumbent if the Holm-adjusted one-sided p < alpha; the variable is kept or dropped by the acceptance rule of settings_r4.toml [protocol], not by this test"
alpha = 0.05
family = "r4-v04-vs-incumbent"

alternatives_considered = "a win can come from the shorter or longer estimation sample the change implies, from the window (checked by the rolling window), or from revisions in the single pinned vintage; with about fifty sequential tests on the same origins some wins are chance, which the holdout checks"
+++

# H-0795: R4 V04 (swap the foreign-demand weights: fdem_dest = log( sum_r v_r ) vs incumbent: export price, medium horizons

## Rationale

Round four, block 1 (`forecasting/competition/settings_r4.toml`): Tatu asked on
2026-12-15 for every candidate of the BVAR variable long-list to be tested, most valuable
first. Test `V04` (long-list rank 4): swap the foreign-demand weights: fdem_dest = log( sum_r v_r * M_r,t / 100 ), v_r = Finland's goods exports to the members of CPB region r (IMF IMTS, FI_IMF_IMTS_EXP_BY_PARTNER_A, XG_FOB_USD by counterpart) as a share of its exports to all mapped partners, from the latest year y with y + 2 <= the origin's year (the BIS publication lag); regions and M_r as settings_r3.toml [models.B1-CPB]. Family `r4-v04-vs-incumbent`: this
test's four targets and three horizon groups, Holm-adjusted together.

## Data needed

All series listed are pinned in `data/series.toml`.
