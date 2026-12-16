+++
id = "H-1107"
title = "R5 add-on (B1-CPB-L2 + price indices + euro-area demand split) vs B1-CPB-L2: export price, medium horizons, prospective"
registered = "2026-12-16"
status = "registered"

statement = "R5-ADDON (B1-CPB-L2 plus the export and import price indices and foreign demand split into the euro area and the rest of the world: round-four changes V08, V09, V20) has a lower mean scaled absolute forecast error than B1-CPB-L2 for Finland's export price (FI_EXP_PRICE_SA), steps 6-13 after the last published quarter, in forecasts logged before their target quarters were published"
prediction = "aimed at this target: lower error expected; reported only, not decided on at the decision point (settings_r5.toml [protocol])"
series = ['BIS_EER_WEIGHTS_BROAD', 'CHN_UNIDO_IIP_SA_M', 'DEU_UNIDO_IIP_SA_M', 'EA_EUROSTAT_EURUSD_M', 'FIN_UNIDO_IIP_SA_M', 'FI_BIS_EER_M', 'FI_NAIO_USE_BP_IMP_A', 'FI_NAIO_USE_BP_TOTAL_A', 'FI_PRICE_EXPIMP_M', 'FI_QNA_DEMAND_Q', 'FI_QNA_EXP_Q', 'FI_QNA_IMP_Q', 'FI_TULLI_SITC1_HIST_M', 'FI_TULLI_SITC1_M', 'GBR_UNIDO_IIP_SA_M', 'NLD_UNIDO_IIP_SA_M', 'NOR_UNIDO_IIP_SA_M', 'POL_UNIDO_IIP_SA_M', 'SWE_UNIDO_IIP_SA_M', 'USA_UNIDO_IIP_SA_M', 'WORLD_CPB_WTM_M']
sample = "prospective only: the scored round per origin of forecasts/competition/r5/log.csv (settings_r5.toml [protocol] scored_round), origins from 2026Q3, steps 6-13, target quarters first released after registration, up to the decision point (when the first release of eight new quarters (the eighth target quarter after 2026Q3, i.e. 2028Q3) is pinned); no quarter published before registration is scored"
transforms = "FI_EXP_PRICE_SA: as settings_r3.toml [targets]; model inputs as settings_r5.toml; every transform fitted inside each origin's expanding estimation window; truth = first release, latest release reported"
test = "one-sided Diebold-Mariano with HLN correction on mean scaled absolute errors over the group's steps; settings forecasting/competition/settings.toml sha256 e2f4c1b4efb464f79e84ec0c14368cb928a9755b2e6e0efc07a77b058fdc478e, forecasting/competition/settings_r4.toml sha256 83fa750d3c2adc585c28972bfa31cda2175f06d1c5193d4524447c21d2b3a8aa, forecasting/competition/settings_r5.toml sha256 776310dbeb82c98df82f93672da29527e727193088e575695f0bdc9a2696e3e4"
decision_rule = "challenger beats incumbent if the Holm-adjusted one-sided p < alpha; R5-ADDON replaces B1-CPB-L2 only by the acceptance rule of settings_r5.toml [protocol], not by this test"
alpha = 0.05
family = "r5-addon-vs-b1-cpb-l2"

alternatives_considered = "with few new quarters the test has little power; a win or loss can come from one large surprise (for example a commodity price shock moving the deflators) or from revisions between first and latest release, which are reported side by side"
+++

# H-1107: R5 add-on (B1-CPB-L2 + price indices + euro-area demand split) vs B1-CPB-L2: export price, medium horizons, prospective

## Rationale

Round five (`forecasting/competition/settings_r5.toml`). Round four's final 19-variable
BVAR overfit: on the holdout it beat B1-CPB-L2 only on export volumes. Tatu chose on
2026-12-16 to keep B1-CPB-L2 as the baseline and to test a small add-on chosen by economic
prior: the monthly export and import price indices (early readings of the two deflator
targets) and foreign demand split into the euro area and the rest of the world. Every
published quarter was already used in round four, so the add-on is scored only on
forecasts logged before their target quarters are published. Family `r5-addon-vs-b1-cpb-l2`: four
targets and three horizon groups, Holm-adjusted together.

## Data needed

All series listed are pinned in `data/series.toml`. Scoring needs later vintages of
`FI_QNA_EXP_Q` and `FI_QNA_IMP_Q`, promoted to `data/raw/` as they are released.
