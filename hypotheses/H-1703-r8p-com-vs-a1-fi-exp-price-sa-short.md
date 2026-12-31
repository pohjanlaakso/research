+++
id = "H-1703"
title = "R8 A1-COM vs A1: export price, short horizons, prospective"
registered = "2026-12-31"
status = "registered"

statement = "A1-COM (the bridge pool A1 plus Brent and a broad commodity index, both in euro) has a lower mean scaled absolute forecast error than A1 for Finland's export price (FI_EXP_PRICE_SA), steps 3-5 after the last published quarter, in forecasts logged before their target quarters were published"
prediction = "lower loss expected for the challenger, because commodity prices reach the trade deflators with a lag"
series = ['EA_EUROSTAT_EURUSD_M', 'FI_BIS_EER_M', 'FI_PRICE_EXPIMP_M', 'FI_QNA_EXP_Q', 'WORLD_IMF_BRENT_M', 'WORLD_IMF_COMMODITY_INDEX_M']
sample = "prospective only: the first valid round per origin (settings_r8.toml [scoring] stage2) in forecasts/competition/r8/log.csv, origins from 2026Q3, steps 3-5, target quarters first released after registration, up to the first release of 2029Q3"
transforms = "FI_EXP_PRICE_SA: as settings_r3.toml [targets]; indicators and models as settings_r8.toml [models.A1] and [models.A1-COM]; everything fitted inside each origin's estimation window"
test = "one-sided Diebold-Mariano with HLN correction on the MASE loss over the group's steps; settings forecasting/competition/settings.toml sha256 e2f4c1b4efb464f79e84ec0c14368cb928a9755b2e6e0efc07a77b058fdc478e, forecasting/competition/settings_r3.toml sha256 05788dea1c584222387d8fdc783154badaa309148615dd640bcc2e1944ba0da5, forecasting/competition/settings_r8.toml sha256 1d358071c323ab00b43b2065b08617a71bb1915860cc4f3f95142dc13a55bb17"
decision_rule = "challenger beats incumbent if the Holm-adjusted one-sided p < alpha; adoption follows settings_r8.toml [scoring] stage2_outcome"
alpha = 0.05
family = "r8p-com-vs-a1"

alternatives_considered = "chance, since the indicators were picked after an exploratory comparison of several; the 2020-2022 energy swings alone; a larger pool rather than commodity information; revisions, which the backtest ignores"
+++

# H-1703: R8 A1-COM vs A1: export price, short horizons, prospective

## Rationale

Round eight (`forecasting/competition/settings_r8.toml`). An exploratory test outside this
repository suggested that commodity prices help the trade deflators about a year ahead, once
the monthly price indices no longer carry the signal. That test covered the backtest origins,
so the backtest (stage 1) is descriptive and only the prospective stage 2 can confirm it.
Family `r8p-com-vs-a1`: 2 tests, Holm-adjusted together.

## Data needed

All series listed are pinned in `data/series.toml`. Scoring needs later vintages of them, promoted as they are released.
