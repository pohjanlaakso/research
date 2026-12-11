+++
id = "H-0003"
title = "H1 sides: export volume, medium horizons"
registered = "2026-12-11"
status = "registered"

statement = "the frontier-side equal-weight combination has a lower mean scaled absolute forecast error than the standard-side equal-weight combination for Finland's export volume (FI_EXP_VOL_SA), steps 6-13 after the last published quarter, expanding-window backtest"
prediction = "no gain expected (literature: standard models stronger one to three years out)"
series = ['BIS_EER_WEIGHTS_BROAD', 'CHN_UNIDO_IIP_SA_M', 'DEU_UNIDO_IIP_SA_M', 'FIN_UNIDO_IIP_SA_M', 'FI_BIS_EER_M', 'FI_NAIO_USE_BP_IMP_A', 'FI_NAIO_USE_BP_TOTAL_A', 'FI_PRICE_EXPIMP_M', 'FI_QNA_DEMAND_Q', 'FI_QNA_EXP_Q', 'FI_QNA_IMP_Q', 'FI_TULLI_SITC1_HIST_M', 'FI_TULLI_SITC1_M', 'GBR_UNIDO_IIP_SA_M', 'NLD_UNIDO_IIP_SA_M', 'NOR_UNIDO_IIP_SA_M', 'POL_UNIDO_IIP_SA_M', 'SWE_UNIDO_IIP_SA_M', 'USA_UNIDO_IIP_SA_M', 'WORLD_CPB_WTM_M']
sample = "origins 2012Q4-2026Q2 with every outcome of steps 6-13 published; estimation from 1990Q1 (or the first quarter all series exist), expanding window; the 40-quarter rolling window is reported as robustness, not used in the decision"
transforms = "log levels of FI_EXP_VOL_SA as built by features/specs.toml; model inputs as in forecasting/competition/settings.toml; every transform fitted inside each estimation window (design v5 section 8.4)"
test = "one-sided Diebold-Mariano with HLN correction on mean scaled absolute errors over the group's steps, settings in forecasting/competition/settings.toml sha256 6ccfd69c1140aa46766f0558e45ca8d99abeccca919b756383f2ed3c83308d4a"
decision_rule = "challenger beats incumbent if the Holm-adjusted one-sided p < alpha"
alpha = 0.05
family = "h1-sides"

alternatives_considered = "a win can come from the window (checked by the rolling-window result) or from revisions in the single pinned vintage, which favour no model by design but are not reproduced"
+++

# H-0003: H1 sides: export volume, medium horizons

## Rationale

Design v5 (`docs/design/trade-models-v2.md`, merged in PR 25) and its literature review
(`notes/2026-12-10-trade-model-literature-review.md`). Challenger: the frontier-side equal-weight combination.
Incumbent: the standard-side equal-weight combination. Family `h1-sides`: this comparison for the four targets and the
three horizon groups, Holm-adjusted together.

## Data needed

All series listed are pinned in `data/series.toml`. C2 candidates are registered
separately.
