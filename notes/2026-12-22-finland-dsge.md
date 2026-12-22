---
title: Estimated DSGE model of Finland
question: How do world demand, the euro, the ECB rate, energy prices, export market share and government spending move Finland's economy and trade in an estimated DSGE model, and does it forecast trade as well as the BVAR?
author: Claude (claude-opus-5-6)
created: 2026-12-22
status: draft
series: [FI_QNA_EXP_Q, FI_QNA_IMP_Q, FI_QNA_DEMAND_Q, WORLD_CPB_WTM_M, EA_EUROSTAT_EURUSD_M, RATES_EUROSTAT_3M_Q, FI_EUROSTAT_NAQ_GDP_Q, FI_EUROSTAT_NAQ_EMP_Q, FI_NAIO_IOT_IXI_TOTAL_A, FI_NAIO_IOT_IXI_IMP_A, FI_BIS_EER_M, BIS_EER_WEIGHTS_BROAD, PARTNERS_BIS_EER_M]
results: [findsge.*]
---

# Estimated DSGE model of Finland

## Question

How do world demand, the euro, the ECB rate, energy prices, export market share and government spending move Finland's economy and trade in an estimated DSGE model, and does it forecast trade as well as the BVAR?

## Model

- [MODEL] Small open economy inside the euro area with optimising and hand-to-mouth households, sticky prices and wages, capital, foreign debt, imported inputs and gradual import-price pass-through. Equations: `findsge/README.md`. It has 17 observed quarterly series, 17 shocks plus 5 timing-noise terms, and 41 estimated parameters.
- [MODEL] Estimated by Bayesian methods on data from `2000Q1` to `2026Q3`: 4 chains, 8000 draws kept, largest split R-hat 1.013. The scenario bands use 200 of the draws, the parameter table all of them. Forecasts and the backtest use the posterior mode.
- [MODEL] Total import content, direct and embodied, from the input-output tables of 2023, scaled so that total imports match their share of GDP: consumption 23 percent, investment 34, government consumption 11, exports 39.

## Estimates

[MODEL] Posterior median with the 10th to 90th percentile; prior mean for comparison.
| Parameter | Prior mean | Posterior |
| --- | ---: | --- |
| consumption habit (`h`) | 0.50 | 0.97 (0.95 to 0.98) |
| share of hand-to-mouth households (`s_r`) | 0.30 | 0.13 (0.08 to 0.19) |
| investment adjustment cost (`S`) | 5.00 | 22.40 (17.26 to 28.29) |
| domestic price stickiness (`xi_p`) | 0.50 | 0.93 (0.91 to 0.95) |
| wage stickiness (`xi_w`) | 0.50 | 0.96 (0.95 to 0.98) |
| export price elasticity, long run (`eta_x`) | 1.50 | 1.19 (1.00 to 1.43) |
| inertia of foreign buyers' response (`rho_qx`) | 0.50 | 0.68 (0.53 to 0.90) |
| export price stickiness (`xi_x`) | 0.50 | 0.92 (0.87 to 0.96) |
| share of exports priced at world prices (`phi_x`) | 0.50 | 0.47 (0.37 to 0.56) |
| import substitution elasticity, long run (`sigma_m`) | 0.95 | 0.78 (0.57 to 1.04) |
| inertia of Finnish buyers' response (`rho_qm`) | 0.50 | 0.98 (0.93 to 0.99) |
| import price stickiness (`xi_m`) | 0.50 | 0.89 (0.85 to 0.92) |
| share of imports priced at world prices (`phi_m`) | 0.50 | 0.29 (0.19 to 0.39) |
| retail stickiness of imported goods (`xi_r`) | 0.50 | 0.84 (0.76 to 0.90) |
| energy share of import prices (`theta_e`) | 0.15 | 0.04 (0.03 to 0.05) |

## Scenarios

[MODEL] Deviation from baseline in percent, posterior median; 10th to 90th percentile in brackets for the first-year average (for consumer prices, the fourth quarter). Other foreign variables stay at baseline. The euro scenario is a 10 percent fall of the euro's own effective rate, which moves Finland's effective rate by 0.52 times as much. The ECB scenario raises the rate by one percentage point, fading by a fifth each quarter. The energy scenario lasts four quarters. The market-share and government scenarios are one shock of the stated size in the first quarter, which then fades slowly at the estimated rate. The world demand, euro, ECB and energy paths are sequences of surprises: in each quarter people expect the foreign variables to follow their usual dynamics, not the path imposed.
| Scenario | GDP, first year | GDP, third year | GDP, tenth year | Exports, first year | Imports, first year | Consumer prices after four quarters |
| --- | --- | ---: | ---: | --- | --- | --- |
| World demand 1 percent lower, lasting | -0.42 (-0.47 to -0.39) | -0.69 | -0.62 | -0.99 (-1.00 to -0.99) | -0.61 (-0.67 to -0.57) | -0.12 (-0.17 to -0.08) |
| Euro 10 percent weaker, lasting | 1.05 (0.77 to 1.29) | 2.15 | 1.62 | 1.81 (0.91 to 2.41) | 1.32 (0.88 to 1.67) | 0.92 (0.80 to 1.06) |
| ECB rate one point higher | -0.59 (-0.72 to -0.51) | -0.79 | 0.08 | 0.00 (0.00 to 0.01) | -0.71 (-0.86 to -0.63) | -0.06 (-0.14 to -0.01) |
| Energy price 20 percent higher | -0.10 (-0.17 to -0.05) | -0.07 | 0.01 | -0.01 (-0.03 to 0.00) | -0.17 (-0.23 to -0.12) | 0.06 (0.01 to 0.10) |
| Export market share 5 percent lower at first, fading | -1.54 (-1.70 to -1.39) | -1.62 | -0.81 | -4.89 (-4.99 to -4.71) | -2.36 (-2.57 to -2.18) | -0.21 (-0.33 to -0.12) |
| Government consumption up 1 percent of GDP at first, fading | 0.94 (0.88 to 0.99) | 0.72 | 0.13 | 0.00 (-0.01 to 0.00) | 0.37 (0.33 to 0.41) | 0.08 (0.05 to 0.12) |

## Forecast accuracy

[MODEL] Mean absolute scaled error of the DSGE relative to the BVAR (`B1-CPB-L2`) on the same forecasts, 54 origins from `2013Q1` to `2026Q2`; below one means that the DSGE is more accurate. Coverage is the share of outcomes inside each model's 80 percent band. The DSGE is re-estimated at every origin and forecasts at its posterior mode, so its bands leave out parameter uncertainty; the BVAR's bands include it.
| Variable | Quarters ahead | DSGE error / BVAR error | Coverage DSGE | Coverage BVAR |
| --- | --- | ---: | ---: | ---: |
| Export volume | 1 to 2 | 0.97 | 90 | 93 |
| Export volume | 3 to 5 | 1.05 | 94 | 97 |
| Export volume | 6 to 13 | 0.93 | 99 | 100 |
| Import volume | 1 to 2 | 1.03 | 79 | 91 |
| Import volume | 3 to 5 | 1.07 | 76 | 91 |
| Import volume | 6 to 13 | 1.10 | 79 | 96 |
| Export price | 1 to 2 | 1.05 | 66 | 76 |
| Export price | 3 to 5 | 1.05 | 61 | 69 |
| Export price | 6 to 13 | 1.00 | 62 | 64 |
| Import price | 1 to 2 | 1.01 | 74 | 69 |
| Import price | 3 to 5 | 1.06 | 69 | 71 |
| Import price | 6 to 13 | 0.98 | 69 | 70 |

[MODEL] The DSGE is more accurate in 3 of 12 groups; the geometric mean of the ratios is 1.02.

## Forecast from the latest quarter

[MODEL] Change from `2026Q3` to `2029Q4`, percent; the DSGE at its posterior mode.
| Variable | DSGE | BVAR |
| --- | ---: | ---: |
| Export volume | 12.0 | 11.5 |
| Import volume | 9.2 | 9.1 |
| Export price | 5.4 | 3.8 |
| Import price | 11.6 | 4.9 |
| GDP | 5.1 | not a target |

## Interpretation

- [INTERP] After a lasting fall in world demand domestic costs fall and competitiveness improves, as intended, but only a small part of the lost GDP is regained within ten years. [MODEL] GDP is -0.69 percent from baseline in the third year and -0.62 in the tenth. [INTERP] A likely reason for the slow recovery is that estimated prices and wages are very sticky; this was not isolated in a separate run.
- [MODEL] Foreign shocks explain 78 percent of the model's forecast-error variance for exports 13 quarters ahead, 81 percent for GDP, 77 for imports and 94 for import prices. The shares leave out the timing noise in published volumes and the statistical discrepancy in GDP.
- [INTERP] The effect of the euro on consumer prices is gradual but still on the high side. [MODEL] A 10 percent fall of the euro raises consumer prices by 0.92 percent after four quarters. [INTERP] A published study of euro area consumer prices finds less than half of that (https://econpapers.repec.org/RePEc:zbw:zewdip:877). In this model the same fall of the euro moves Finland's effective rate less than the euro's own, which makes the gap larger than it looks. [MODEL] In the first year import prices rise by 2.7 percent and GDP by 1.05 percent. [INTERP] The GDP effect is also large; the ECB rate does not respond in this scenario, and in reality it could.
- [INTERP] As a forecaster of trade the model is about level with the BVAR, not better: it does well on export volumes further ahead and worse on import volumes at every horizon. The BVAR remains the forecast; this model is for scenarios and for explaining it.
- [INTERP] The DSGE's 80 percent bands for prices are too narrow at every horizon (coverage table above), so its uncertainty about prices should be read as a lower bound. Leaving out parameter uncertainty may be part of the reason, but the BVAR's price bands are also too narrow.
- [INTERP] The two models disagree most on import prices: [MODEL] the DSGE has them rising 11.6 percent to `2029Q4`, the BVAR 4.9. The model's input series for the foreign price of Finland's imports, constructed from world trade prices and exchange rates (`findsge/data.py`), rises 8.4 percent from `2025Q4` to `2026Q2`. [INTERP] The DSGE treats the foreign increase as permanent and passes the rest of it on slowly. If the increase reverses, its import-price forecast is too high.

## Choices flagged for review

- [INTERP] The structure was chosen on the full sample, including a sticky retail price for imported goods, timing noise in the trade volumes and a constant markup in export prices. The backtest is therefore not a blind test of the structure, and no significance tests are reported.
- [INTERP] For habit, price and wage stickiness, price indexation, investment costs and the export elasticity the priors are those of the Bank of Finland's Aino 2.0; the prior for the import elasticity is centred close to one, as Aino assumes between domestic and imported consumer goods, the one for the energy share on Aino's oil share, and the rest are project choices (`findsge/model.py`). Aino's estimates are not used as priors, because its Finnish sample overlaps with this one (https://publications.bof.fi/bitstream/10024/47826/2/BoF_DP_1616.pdf).
- [INTERP] The long-run import elasticity is barely identified by the data, so its estimate leans on the prior. Scenario results for imports inherit that.
- [MODEL] The estimated habit is 0.97. [INTERP] That is close to Aino's estimate (https://publications.bof.fi/bitstream/10024/47826/2/BoF_DP_1616.pdf), but it means that households that can borrow adjust their spending to interest rates only slowly.
- [INTERP] Taxes, transfers, banks, housing and public employment are left out, and hand-to-mouth households consume their labour income. The government scenario has no financing side.
- [INTERP] The euro scenario holds foreign prices, foreign demand and the ECB rate fixed; the ECB scenario holds the euro and foreign demand fixed, so it leaves out the channels through which a rate change would reach exports. The two shocks may come together in practice, which neither scenario shows. [MODEL] In the model the ECB rate has an autoregressive coefficient of 0.97. [INTERP] People therefore expect a rise to last much longer than the imposed path, and the ECB scenario overstates the effect of a rise that is known to fade quickly.
- [INTERP] The four chains agree closely but not perfectly (split R-hat above); longer chains would make the medians and bands more precise.

## Data gaps

- [INTERP] At the forecast origin's cut-off the project's release-lag rule leaves out the last quarter of the world trade, foreign price and energy series, and the Kalman filter treats them as missing. For the domestic series the three worst pandemic quarters are treated as missing, but forecasts made in them start from the published level, so they carry the slump forward.
- [INTERP] The backtest starts one quarter later than the BVAR's, because under the project's three-year publication lag no input-output table is available before that. The data are today's vintage, not the figures available at each origin.
- [INTERP] The solution was not cross-checked in Dynare, which is not available here. The solver is tested against analytical cases.

## Sources

- [INTERP] Aino 2.0, the Bank of Finland's model, also estimates very high habit persistence. It describes the pass-through of exchange rates to import prices as low. Source: https://publications.bof.fi/bitstream/10024/47826/2/BoF_DP_1616.pdf
> The posterior mean of the parameter measuring the degree of external consumption habits is estimated to be very high (0.95).
> The exchange rate pass-through is therefore quite low in Finland, as only 23% of an exchange rate movement is passed through to the price of imported goods.
- [INTERP] A study of the euro's exchange rate finds a smaller effect on euro area consumer prices than this model finds for Finland. Source: https://econpapers.repec.org/RePEc:zbw:zewdip:877
> We find that in response to a ten percent depreciation of the euro nominal effective exchange rate index, the HICP tends to increase by 0,4 percent after 12 months. The total effect amounts to 0,8 percent and the adjustment of consumer prices is completed after three years.

## Recheck

`python findsge/report_2026Q3.py` then `python findsge/write_note.py`.
