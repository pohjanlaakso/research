+++
id = "H-1318"
title = "P1 round P1 vs B1-CPB-L2: import price deflator, medium horizons"
registered = "2026-12-16"
status = "registered"

statement = "P1 (Freystätter's pricing equation, the restricted case of PTECM) has a lower mean scaled absolute forecast error than B1-CPB-L2 (the baseline Bayesian VAR) for Finland's import price deflator (FI_IMP_PRICE_SA), steps 6-13 after the last published quarter, expanding-window backtest"
prediction = "no direction recorded before testing"
series = ['EA_EUROSTAT_EURUSD_Q', 'FI_BIS_EER_M', 'FI_EUROSTAT_NAQ_EMP_Q', 'FI_EUROSTAT_NAQ_GDP_Q', 'FI_QNA_DEMAND_Q', 'FI_QNA_EXP_Q', 'FI_QNA_IMP_Q', 'WORLD_CPB_WTM_M']
sample = "decision origins 2012Q4-2024Q3 with every outcome of steps 6-13 published; estimation from 2000Q1, expanding window; the 40-quarter rolling window and the holdout origins 2024Q4-2026Q3 are reported, not used in the decision; B1-CPB-L2 forecasts are the cached round-three outputs named in the settings"
transforms = "FI_IMP_PRICE_SA: log implicit deflator, published seasonally and working-day adjusted: FI_EXP_PRICE_SA = log(P6K kausitcp) - log(P6K kausitvv2015) of FI_QNA_EXP_Q; FI_IMP_PRICE_SA likewise with P7R of FI_QNA_IMP_Q (as round three); model inputs as forecasting/price/settings_p1.toml [data]; every parameter, mean and filter fitted inside each estimation window"
test = "one-sided Diebold-Mariano (H1: challenger loss lower), Newey-West lag hmax-1 with 1/n autocovariances, HLN correction with h' = hmax, Student-t with n-1 degrees of freedom (as forecasting/competition/evaluate.py dm_one_sided); settings forecasting/price/settings_p1.toml sha256 bfefc01158abb0b20c99ca23379286454488c0da6d7418e94fc65044dc48f4d8"
decision_rule = "challenger beats opponent if the Holm-adjusted one-sided p < alpha"
alpha = 0.05
family = "p1-price-round"

alternatives_considered = "a win can come from the opponent's cached forecasts having been produced with code of another branch (PR #34), from revisions in the single pinned vintage (not reproduced), or from luck across 24 tests (Holm guards the last)"
+++

# H-1318: P1 round P1 vs B1-CPB-L2, import price deflator, medium horizons

## Rationale

Contender #2 of the price top 10 (pass-through ECM) and Freystätter (2003) as its restricted
case, approved by Tatu on 2026-12-16 (settings file header). The BVAR baseline loses to the
univariate benchmark on prices; this round asks whether an error-correction model with
partial exchange-rate pass-through and a cost gap does better.

## Data needed

All series listed are pinned in `data/series.toml`. Opponent forecasts:
`forecasts/price/opponents/` (sha256 in the settings file).
