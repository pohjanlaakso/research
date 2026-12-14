+++
id = "H-0607"
title = "R2 the round-two final combination vs FINAL: import volume, nowcast horizons"
registered = "2026-12-14"
status = "registered"

statement = "the round-two final combination has a lower mean scaled absolute forecast error than the round-one final combination for Finland's import volume (FI_IMP_VOL_SA), steps 1-2 after the last published quarter, expanding-window backtest"
prediction = "no direction recorded before testing"
series = ['BIS_EER_WEIGHTS_BROAD', 'CHN_UNIDO_IIP_SA_M', 'DEU_UNIDO_IIP_SA_M', 'FIN_UNIDO_IIP_SA_M', 'FI_BIS_EER_M', 'FI_PRICE_EXPIMP_M', 'FI_QNA_EXP_Q', 'FI_QNA_IMP_Q', 'FI_TULLI_SITC1_HIST_M', 'FI_TULLI_SITC1_M', 'GBR_UNIDO_IIP_SA_M', 'NLD_UNIDO_IIP_SA_M', 'NOR_UNIDO_IIP_SA_M', 'POL_UNIDO_IIP_SA_M', 'SWE_UNIDO_IIP_SA_M', 'USA_UNIDO_IIP_SA_M', 'WORLD_CPB_WTM_M']
sample = "origins 2012Q4-2026Q2 with every outcome of steps 1-2 published; estimation from 1990Q1 (or the first quarter all series exist), expanding window; the 40-quarter rolling window is reported as robustness, not used in the decision"
transforms = "log levels of FI_IMP_VOL_SA as built by features/specs.toml; model inputs as in forecasting/competition/settings_r2.toml; every transform fitted inside each estimation window (design v5 section 8.4)"
test = "one-sided Diebold-Mariano with HLN correction on mean scaled absolute errors over the group's steps, settings in forecasting/competition/settings.toml sha256 e2f4c1b4efb464f79e84ec0c14368cb928a9755b2e6e0efc07a77b058fdc478e and forecasting/competition/settings_r2.toml sha256 aa1bb6b9007541f94486d1e1b833404dcc0d87de890e552f1dde2845c291a33c"
decision_rule = "challenger beats incumbent if the Holm-adjusted one-sided p < alpha"
alpha = 0.05
family = "r2-r2final-vs-final"

alternatives_considered = "a win can come from the window (checked by the rolling-window result), from revisions in the single pinned vintage, or, for C2, from pretraining data that overlaps the backtest (handled by the clean-origin rule)"

[[amendments]]
date = "2026-12-14"
fields = ["test"]
reason = "settings_r2.toml [models.C2] amended after the first C2 results (code review 40, F2), flagged for Tatu's review: the zero-shot C2 competitors run univariate for every candidate instead of with indicator covariates where a model accepts them. Other competitors are unchanged; the settings hash in test changes accordingly."

[[amendments]]
date = "2026-12-14"
fields = ["test"]
reason = "settings_r2.toml header comment corrected (code review 41, F1): it said nothing was chosen after seeing a round-two result, which the C2 amendment above contradicts; it now names the amended entries as changed after first results and flagged for Tatu's review. No setting changed; the settings hash in test changes accordingly."
+++

# H-0607: R2 the round-two final combination vs FINAL: import volume, nowcast horizons

## Rationale

Round-two proposal (`docs/design/round2-ml-proposal.md`), approved by Tatu on 2026-12-14:
every machine-learning competitor faces B1 and the benchmark head to head at every horizon.
Challenger: the round-two final combination. Incumbent: the round-one final combination. Family `r2-r2final-vs-final`: this comparison
for the four targets and the three horizon groups, Holm-adjusted together.

## Data needed

All series listed are pinned in `data/series.toml`.
