+++
id = "H-0009"
title = "H1 sides: import volume, medium horizons"
registered = "2026-12-11"
status = "registered"

statement = "the frontier-side equal-weight combination has a lower mean scaled absolute forecast error than the standard-side equal-weight combination for Finland's import volume (FI_IMP_VOL_SA), steps 6-13 after the last published quarter, expanding-window backtest"
prediction = "no gain expected (literature: standard models stronger one to three years out)"
series = ['BIS_EER_WEIGHTS_BROAD', 'CHN_UNIDO_IIP_SA_M', 'DEU_UNIDO_IIP_SA_M', 'FIN_UNIDO_IIP_SA_M', 'FI_BIS_EER_M', 'FI_NAIO_USE_BP_IMP_A', 'FI_NAIO_USE_BP_TOTAL_A', 'FI_PRICE_EXPIMP_M', 'FI_QNA_DEMAND_Q', 'FI_QNA_EXP_Q', 'FI_QNA_IMP_Q', 'FI_TULLI_SITC1_HIST_M', 'FI_TULLI_SITC1_M', 'GBR_UNIDO_IIP_SA_M', 'NLD_UNIDO_IIP_SA_M', 'NOR_UNIDO_IIP_SA_M', 'POL_UNIDO_IIP_SA_M', 'SWE_UNIDO_IIP_SA_M', 'USA_UNIDO_IIP_SA_M', 'WORLD_CPB_WTM_M']
sample = "origins 2012Q4-2026Q2 with every outcome of steps 6-13 published; estimation from 1990Q1 (or the first quarter all series exist), expanding window; the 40-quarter rolling window is reported as robustness, not used in the decision"
transforms = "log levels of FI_IMP_VOL_SA as built by features/specs.toml; model inputs as in forecasting/competition/settings.toml; every transform fitted inside each estimation window (design v5 section 8.4)"
test = "one-sided Diebold-Mariano with HLN correction on mean scaled absolute errors over the group's steps, settings in forecasting/competition/settings.toml sha256 e2f4c1b4efb464f79e84ec0c14368cb928a9755b2e6e0efc07a77b058fdc478e"
decision_rule = "challenger beats incumbent if the Holm-adjusted one-sided p < alpha"
alpha = 0.05
family = "h1-sides"

alternatives_considered = "a win can come from the window (checked by the rolling-window result) or from revisions in the single pinned vintage, which favour no model by design but are not reproduced"

[[amendments]]
date = "2026-12-11"
fields = ["test"]
reason = "settings.toml amended before any round-1 result was final, on Tatu's decisions of 2026-12-11 after code review: B1 adds the import demand and relative import price so the import ECMs use B1 posterior draws as registered in [models.B2] future_drivers (review F1); Customs values are seasonally adjusted per origin with robust STL instead of X-13 (review F5). The settings hash in test changes accordingly."

[[amendments]]
date = "2026-12-11"
fields = ["test"]
reason = "settings.toml [combination] amended for round 1, flagged for Tatu's review: the combination's 80% interval uses empirical quantiles of its own past log errors because only B1 has a predictive density yet (code review round 2, F3). The tests themselves are unchanged; the settings hash in test changes accordingly."

[[amendments]]
date = "2026-12-11"
fields = ["test"]
reason = "settings.toml amended: E1, a univariate unobserved-components model (local linear trend, damped stochastic cycle, irregular; Kalman filter inside each window), joins the standard side and the combination's candidate members, as Tatu approved on 2026-12-11. Comparisons that name other models are unchanged; the settings hash in test changes accordingly."

[[amendments]]
date = "2026-12-14"
fields = ["test"]
reason = "settings.toml [models.E1] amended on 2026-12-14, approved by Tatu: E1's cycle period and damping are chosen on a fixed grid (periods 6-48 quarters, damping 0.6-0.97) by profile likelihood, the variances by maximum likelihood at each grid point, because the free search reached different optima on different CPUs. Made after the first round-1 results. The settings hash in test changes accordingly."
+++

# H-0009: H1 sides: import volume, medium horizons

## Rationale

Design v5 (`docs/design/trade-models-v2.md`, merged in PR 25) and its literature review
(`notes/2026-12-10-trade-model-literature-review.md`). Challenger: the frontier-side equal-weight combination.
Incumbent: the standard-side equal-weight combination. Family `h1-sides`: this comparison for the four targets and the
three horizon groups, Holm-adjusted together.

## Data needed

All series listed are pinned in `data/series.toml`. C2 candidates are registered
separately.
