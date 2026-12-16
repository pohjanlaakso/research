---
title: P1 price round - pass-through ECM and the P1 pricing equation vs the BVAR and benchmark
question: Do a pass-through error-correction model (PTECM) and the pricing equation of the cited study (P1) forecast Finland's export and import price deflators better than B1-CPB-L2 and BENCH?
author: Claude (claude-opus-5-5)
created: 2026-12-16
status: draft
series: [FI_QNA_EXP_Q, FI_QNA_IMP_Q, FI_QNA_DEMAND_Q, WORLD_CPB_WTM_M, EA_EUROSTAT_EURUSD_Q, FI_EUROSTAT_NAQ_GDP_Q, FI_EUROSTAT_NAQ_EMP_Q, FI_BIS_EER_M]
results: [price.p1.H-1301.p_holm, price.p1.H-1302.p_holm, price.p1.H-1303.p_holm, price.p1.H-1304.p_holm, price.p1.H-1305.p_holm, price.p1.H-1306.p_holm, price.p1.H-1307.p_holm, price.p1.H-1308.p_holm, price.p1.H-1309.p_holm, price.p1.H-1310.p_holm, price.p1.H-1311.p_holm, price.p1.H-1312.p_holm, price.p1.H-1313.p_holm, price.p1.H-1314.p_holm, price.p1.H-1315.p_holm, price.p1.H-1316.p_holm, price.p1.H-1317.p_holm, price.p1.H-1318.p_holm, price.p1.H-1319.p_holm, price.p1.H-1320.p_holm, price.p1.H-1321.p_holm, price.p1.H-1322.p_holm, price.p1.H-1323.p_holm, price.p1.H-1324.p_holm, price.p1.expanding.PTECM_vs_B1-CPB-L2.FI_EXP_PRICE_SA.nowcast.ratio, price.p1.expanding.PTECM_vs_B1-CPB-L2.FI_EXP_PRICE_SA.short.ratio, price.p1.expanding.PTECM_vs_B1-CPB-L2.FI_EXP_PRICE_SA.medium.ratio, price.p1.expanding.PTECM_vs_B1-CPB-L2.FI_IMP_PRICE_SA.nowcast.ratio, price.p1.expanding.PTECM_vs_B1-CPB-L2.FI_IMP_PRICE_SA.short.ratio, price.p1.expanding.PTECM_vs_B1-CPB-L2.FI_IMP_PRICE_SA.medium.ratio, price.p1.expanding.PTECM_vs_BENCH.FI_EXP_PRICE_SA.nowcast.ratio, price.p1.expanding.PTECM_vs_BENCH.FI_EXP_PRICE_SA.short.ratio, price.p1.expanding.PTECM_vs_BENCH.FI_EXP_PRICE_SA.medium.ratio, price.p1.expanding.PTECM_vs_BENCH.FI_IMP_PRICE_SA.nowcast.ratio, price.p1.expanding.PTECM_vs_BENCH.FI_IMP_PRICE_SA.short.ratio, price.p1.expanding.PTECM_vs_BENCH.FI_IMP_PRICE_SA.medium.ratio, price.p1.expanding.P1_vs_B1-CPB-L2.FI_EXP_PRICE_SA.nowcast.ratio, price.p1.expanding.P1_vs_B1-CPB-L2.FI_EXP_PRICE_SA.short.ratio, price.p1.expanding.P1_vs_B1-CPB-L2.FI_EXP_PRICE_SA.medium.ratio, price.p1.expanding.P1_vs_B1-CPB-L2.FI_IMP_PRICE_SA.nowcast.ratio, price.p1.expanding.P1_vs_B1-CPB-L2.FI_IMP_PRICE_SA.short.ratio, price.p1.expanding.P1_vs_B1-CPB-L2.FI_IMP_PRICE_SA.medium.ratio, price.p1.expanding.P1_vs_BENCH.FI_EXP_PRICE_SA.nowcast.ratio, price.p1.expanding.P1_vs_BENCH.FI_EXP_PRICE_SA.short.ratio, price.p1.expanding.P1_vs_BENCH.FI_EXP_PRICE_SA.medium.ratio, price.p1.expanding.P1_vs_BENCH.FI_IMP_PRICE_SA.nowcast.ratio, price.p1.expanding.P1_vs_BENCH.FI_IMP_PRICE_SA.short.ratio, price.p1.expanding.P1_vs_BENCH.FI_IMP_PRICE_SA.medium.ratio, price.p1.expanding.PTECM_vs_P1.FI_EXP_PRICE_SA.nowcast.ratio, price.p1.expanding.PTECM_vs_P1.FI_EXP_PRICE_SA.short.ratio, price.p1.expanding.PTECM_vs_P1.FI_EXP_PRICE_SA.medium.ratio, price.p1.expanding.PTECM_vs_P1.FI_IMP_PRICE_SA.nowcast.ratio, price.p1.expanding.PTECM_vs_P1.FI_IMP_PRICE_SA.short.ratio, price.p1.expanding.PTECM_vs_P1.FI_IMP_PRICE_SA.medium.ratio, price.p1.expanding.PTECM.FI_EXP_PRICE_SA.coverage80, price.p1.expanding.PTECM.FI_IMP_PRICE_SA.coverage80, price.p1.expanding.P1.FI_EXP_PRICE_SA.coverage80, price.p1.expanding.P1.FI_IMP_PRICE_SA.coverage80, price.p1.expanding.B1-CPB-L2.FI_EXP_PRICE_SA.coverage80, price.p1.expanding.B1-CPB-L2.FI_IMP_PRICE_SA.coverage80, price.p1.expanding.BENCH.FI_EXP_PRICE_SA.coverage80, price.p1.expanding.BENCH.FI_IMP_PRICE_SA.coverage80, price.p1.holdout.PTECM_vs_B1-CPB-L2.FI_EXP_PRICE_SA.short.n, price.p1.holdout.PTECM_vs_B1-CPB-L2.FI_EXP_PRICE_SA.nowcast.n, price.p1.holdout.PTECM_vs_B1-CPB-L2.FI_EXP_PRICE_SA.short.ratio, price.p1.holdout.PTECM_vs_B1-CPB-L2.FI_IMP_PRICE_SA.short.ratio, price.p1.holdout.PTECM_vs_B1-CPB-L2.FI_EXP_PRICE_SA.nowcast.ratio, price.p1.holdout.PTECM_vs_B1-CPB-L2.FI_IMP_PRICE_SA.nowcast.ratio, price.p1.H-1303.p_value]
---

# P1 price round: pass-through ECM and the P1 pricing equation vs the BVAR and benchmark

## Question

Do a pass-through error-correction model (PTECM) and the cited study's pricing equation as its
restricted case (P1) forecast Finland's export and import price deflators better than the
baseline BVAR (B1-CPB-L2) and the univariate benchmark ensemble (BENCH)?

## Source

- [OBS] P1 follows the study "Price setting behavior in an open economy and the
  determination of Finnish foreign trade prices"
  (https://publications.bof.fi/handle/10024/45684), which models export and import prices
  with sticky prices in both the buyer's and the seller's currency.

## Data

- [OBS] Targets: the export and import implicit deflators of the quarterly national accounts
  (FI_QNA_EXP_Q, FI_QNA_IMP_Q, published seasonally adjusted).
- [OBS] Drivers: CPB advanced economies' export prices and HWWI fuel and non-fuel commodity
  prices (WORLD_CPB_WTM_M) converted to euro with EUR/USD (EA_EUROSTAT_EURUSD_Q); unit labour
  costs from Eurostat national accounts (FI_EUROSTAT_NAQ_GDP_Q, FI_EUROSTAT_NAQ_EMP_Q); the
  GDP deflator (FI_QNA_DEMAND_Q); the BIS nominal effective exchange rate (FI_BIS_EER_M).

## Method

- [MODEL] The design is frozen in forecasting/price/settings_p1.toml; the registered hypotheses
  are `H-1301` to `H-1324`, adjusted by Holm within one family.
  PTECM has a long-run price relation with homogeneity and a short-run equation with the lagged
  gap, competitors' prices, own costs, the exchange rate and commodity prices. P1 keeps only the
  gap (cost weight fixed at one), its own lag and the exchange rate.
- [MODEL] Forecasts are made at every quarter from the first origin in the settings, expanding
  window from the registered start; opponents' forecasts are the cached round-three outputs.
  The loss is the mean scaled absolute error over each horizon group.
- [MODEL] The one-sided Diebold-Mariano test uses the Newey-West (Bartlett) long-run variance
  registered in the settings, as in the earlier competition rounds; this differs from the
  truncated kernel that docs/forecast-methods.md describes for the naive-benchmark report.

## Results

[MODEL] No challenger beat either opponent on any target or horizon group after the Holm
adjustment: the smallest Holm-adjusted p-value of the family is 1.00 and the smallest
unadjusted p-value is 0.29 (`H-1303`).

[MODEL] MASE ratios on the expanding window, decision origins (below 1: the challenger is better):

PTECM vs B1-CPB-L2

| [MODEL] target | nowcast | short | medium |
|---|---|---|---|
| export price | 1.06 | 1.04 | 0.89 |
| import price | 1.06 | 1.06 | 1.01 |

PTECM vs BENCH

| [MODEL] target | nowcast | short | medium |
|---|---|---|---|
| export price | 1.06 | 1.02 | 0.98 |
| import price | 1.11 | 1.06 | 1.07 |

P1 vs B1-CPB-L2

| [MODEL] target | nowcast | short | medium |
|---|---|---|---|
| export price | 1.00 | 1.05 | 0.89 |
| import price | 1.02 | 1.15 | 1.05 |

P1 vs BENCH

| [MODEL] target | nowcast | short | medium |
|---|---|---|---|
| export price | 1.00 | 1.03 | 0.99 |
| import price | 1.06 | 1.14 | 1.12 |

[MODEL] PTECM against its restricted case P1:

| [MODEL] target | nowcast | short | medium |
|---|---|---|---|
| export price | 1.05 | 0.98 | 1.00 |
| import price | 1.04 | 0.93 | 0.96 |

[MODEL] Share of outcomes inside the 80% interval, all steps: PTECM 0.63 (exports) and
0.62 (imports); P1 0.63 and 0.59;
B1-CPB-L2 0.67 and 0.70; BENCH 0.72 and 0.68.

[MODEL] Holdout origins (scored once; 3 origins have every short-group outcome published and
6 every nowcast outcome, so these are noisy): PTECM's short-group ratio to B1-CPB-L2 is 0.65 for exports and
0.78 for imports, but its nowcast ratio is 1.19 and 1.35.

## Interpretation

[INTERP] The cost gap and partial pass-through do not, on their own, turn into better price
forecasts than a univariate benchmark: both models are close to the opponents at most horizons
and worse at the nowcast. The extra terms of PTECM help a little over P1 beyond the nowcast and
hurt at the nowcast, so the general model is not clearly better than its restricted case.
[INTERP] The 80% intervals of all four models are too narrow, PTECM's and P1's most.
[INTERP] For the price tool, the most promising remaining route is information that arrives
before the deflator: the monthly price indices (round six's A1 bridge) and the combinations
in the rest of the top 10.

## Caveats

- [INTERP] One pinned data vintage: real-time revisions are not reproduced.
- [INTERP] The opponents' forecasts are the cached round-three and round-three-b outputs
  from another branch, copied with their checksums; they were not re-run here.
- [INTERP] Competitors' prices are a proxy built from CPB's export prices of the advanced
  economies, not a trade-weighted competitor-price index.
- [INTERP] The reported-only variants named in the settings (dynamic OLS long run, output-gap
  term, GMM estimate of the P1 equation) are not run in this note.
