+++
id = "H-1457"
title = "P2 round R2FINAL vs B1-CPB-L2: export price deflator, medium horizons"
registered = "2026-12-21"
status = "registered"

statement = "R2FINAL (the round-two final combination) has a lower mean scaled absolute forecast error than B1-CPB-L2 (the baseline Bayesian VAR) for Finland's export price deflator (FI_EXP_PRICE_SA), steps 6-13 after the last published quarter, expanding-window backtest"
prediction = "no direction recorded before testing"
series = ['FI_QNA_EXP_Q', 'FI_QNA_IMP_Q']
sample = "decision origins 2012Q4-2024Q3 with every outcome of steps 6-13 published; expanding window; the 40-quarter rolling window and the holdout origins 2024Q4-2026Q3 are reported, not used in the decision; all forecasts are cached backtest outputs named in the settings (no model re-estimated)"
transforms = "FI_EXP_PRICE_SA: log implicit deflator FI_EXP_PRICE_SA = log(P6K kausitcp) - log(P6K kausitvv2015) of FI_QNA_EXP_Q, FI_IMP_PRICE_SA likewise with P7R of FI_QNA_IMP_Q; volumes = log kausitvv2015 (as round three). Its price forecast is implied: log price forecast = log value forecast (FI_<side>_VAL_SA) - log volume forecast (FI_<side>_VOL_SA) of the same model, origin and step."
test = "one-sided Diebold-Mariano (H1: challenger loss lower), Newey-West lag hmax-1 with 1/n autocovariances, HLN correction with h' = hmax, Student-t with n-1 degrees of freedom (as forecasting/price/score_p1.py dm_one_sided); settings forecasting/price/settings_p2.toml sha256 5ed1d9bdfe4c93b97d0b2386c85561da6a4514e33a870a69067204efa7e2ad28"
decision_rule = "challenger beats opponent if the Holm-adjusted one-sided p < alpha"
alpha = 0.05
family = "p2-price"

alternatives_considered = "a win can come from cached forecasts produced with code of other branches and other pinned vintages of the inputs, from revisions in the single pinned QNA vintage (not reproduced), from implied prices inheriting value/volume errors that happen to cancel, or from luck across 66 tests (Holm guards the last)"
+++

# H-1457: P2 round R2FINAL vs B1-CPB-L2, export price deflator, medium horizons

## Rationale

Tatu asked on 2026-12-16 to score the price top-10 contenders in one registered round
with a multiple-testing correction, and on 2026-12-21 to finish every agreed forecasting
task. Rounds one and two scored these models on values and volumes against the old B1
only; this round scores them against the baseline B1-CPB-L2 (and BENCH on prices).

## Data needed

FI_QNA_EXP_Q and FI_QNA_IMP_Q (outcomes), pinned in `data/series.toml`. Forecasts:
`forecasts/price/challengers_p2/` and `forecasts/price/opponents/` (sha256 in the settings).
