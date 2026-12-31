+++
id = "H-1702"
title = "R8 A1-COM vs A1: import price, short horizons, backtest"
registered = "2026-12-31"
status = "registered"

statement = "A1-COM (the bridge pool A1 plus Brent and a broad commodity index, both in euro) has a lower mean scaled absolute forecast error than A1 for Finland's import price (FI_IMP_PRICE_SA), steps 3-5 after the last published quarter, in the expanding-window backtest"
prediction = "lower loss expected for the challenger, because commodity prices reach the trade deflators with a lag"
series = ['EA_EUROSTAT_EURUSD_M', 'FI_BIS_EER_M', 'FI_PRICE_EXPIMP_M', 'FI_QNA_IMP_Q', 'WORLD_IMF_BRENT_M', 'WORLD_IMF_COMMODITY_INDEX_M']
sample = "origins 2012Q4-2026Q2 with the outcomes of steps 3-5 published in the pinned vintage; expanding window; the rolling 40-quarter window and the sample without 2020Q1-2022Q4 are reported; the indicators and the horizon were chosen on these origins, so this is not independent evidence"
transforms = "FI_IMP_PRICE_SA: as settings_r3.toml [targets]; indicators and models as settings_r8.toml [models.A1] and [models.A1-COM]; everything fitted inside each origin's estimation window"
test = "one-sided Diebold-Mariano with HLN correction on the MASE loss over the group's steps; settings forecasting/competition/settings.toml sha256 e2f4c1b4efb464f79e84ec0c14368cb928a9755b2e6e0efc07a77b058fdc478e, forecasting/competition/settings_r3.toml sha256 05788dea1c584222387d8fdc783154badaa309148615dd640bcc2e1944ba0da5, forecasting/competition/settings_r8.toml sha256 1d358071c323ab00b43b2065b08617a71bb1915860cc4f3f95142dc13a55bb17"
decision_rule = "challenger beats incumbent if the Holm-adjusted one-sided p < alpha; the outcome rule of settings_r8.toml [scoring] stage1_outcome can make it a candidate only"
alpha = 0.05
family = "r8-com-vs-a1"

alternatives_considered = "chance, since the indicators were picked after an exploratory comparison of several; the 2020-2022 energy swings alone; a larger pool rather than commodity information; revisions, which the backtest ignores"
+++

# H-1702: R8 A1-COM vs A1: import price, short horizons, backtest

## Rationale

Round eight (`forecasting/competition/settings_r8.toml`). An exploratory test outside this
repository suggested that commodity prices help the trade deflators about a year ahead, once
the monthly price indices no longer carry the signal. That test covered the backtest origins,
so the backtest (stage 1) is descriptive and only the prospective stage 2 can confirm it.
Family `r8-com-vs-a1`: 2 tests, Holm-adjusted together.

## Data needed

All series listed are pinned in `data/series.toml`.
