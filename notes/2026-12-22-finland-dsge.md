---
title: Estimated DSGE model of Finland
question: How do world demand, the euro, the ECB rate, energy prices, export market share and government spending move Finland's economy and trade in an estimated DSGE model, and does it forecast trade as well as the BVAR?
author: Claude (claude-opus-5-6)
created: 2026-12-22
status: draft
series: [FI_QNA_EXP_Q, FI_QNA_IMP_Q, FI_QNA_DEMAND_Q, WORLD_CPB_WTM_M, EA_EUROSTAT_EURUSD_M, RATES_EUROSTAT_3M_Q, FI_EUROSTAT_NAQ_GDP_Q, FI_EUROSTAT_NAQ_EMP_Q, FI_NAIO_IOT_IXI_TOTAL_A, FI_NAIO_IOT_IXI_IMP_A, FI_NAIO_USE_BP_TOTAL_A, FI_BIS_EER_M, BIS_EER_WEIGHTS_BROAD, PARTNERS_BIS_EER_M]
results: [findsge.*]
---

# Estimated DSGE model of Finland

## Question

How do world demand, the euro, the ECB rate, energy prices, export market share and government spending move Finland's economy and trade in an estimated DSGE model, and does it forecast trade as well as the BVAR?

## Model

- [MODEL] Small open economy inside the euro area with optimising and hand-to-mouth households, sticky prices and wages, capital, foreign debt, imported inputs, gradual import-price pass-through and fuel bought directly by households. Equations: `findsge/README.md`. It has 17 observed quarterly series, 17 shocks plus 5 timing-noise terms, and 42 estimated parameters.
- [MODEL] Estimated by Bayesian methods on data from `2000Q1` to `2026Q3`: 4 chains, 11200 draws kept, largest split R-hat 1.007, smallest effective number of draws 801. The bands of the scenarios and the forecast use 200 of the draws, the parameter table all of them. The backtest uses a normal approximation of the posterior at each origin.
- [MODEL] Total import content, direct and embodied, from the input-output tables of 2023, scaled so that total imports match their share of GDP: consumption 23 percent, investment 34, government consumption 11, exports 39.
- [MODEL] Refined fuels are 1.9 percent of household consumption at basic prices (before taxes and trade margins) in the use table of the same year. World energy prices reach consumer prices with this fixed weight and an estimated delay.

## Estimates

[MODEL] Posterior median with the 10th to 90th percentile; prior mean for comparison.
| Parameter | Prior mean | Posterior |
| --- | ---: | --- |
| consumption habit (`h`) | 0.50 | 0.97 (0.95 to 0.98) |
| share of hand-to-mouth households (`s_r`) | 0.30 | 0.13 (0.08 to 0.19) |
| investment adjustment cost (`S`) | 5.00 | 22.42 (17.40 to 28.35) |
| domestic price stickiness (`xi_p`) | 0.50 | 0.94 (0.91 to 0.96) |
| wage stickiness (`xi_w`) | 0.50 | 0.97 (0.95 to 0.98) |
| export price elasticity, long run (`eta_x`) | 1.50 | 1.19 (1.00 to 1.42) |
| inertia of foreign buyers' response (`rho_qx`) | 0.50 | 0.67 (0.52 to 0.83) |
| export price stickiness (`xi_x`) | 0.50 | 0.92 (0.87 to 0.96) |
| share of exports priced at world prices (`phi_x`) | 0.50 | 0.47 (0.37 to 0.56) |
| import substitution elasticity, long run (`sigma_m`) | 0.95 | 0.78 (0.57 to 1.03) |
| inertia of Finnish buyers' response (`rho_qm`) | 0.50 | 0.98 (0.94 to 0.99) |
| import price stickiness (`xi_m`) | 0.50 | 0.88 (0.85 to 0.92) |
| share of imports priced at world prices (`phi_m`) | 0.50 | 0.27 (0.17 to 0.37) |
| retail stickiness of imported goods (`xi_r`) | 0.50 | 0.82 (0.72 to 0.89) |
| energy share of import prices (`theta_e`) | 0.15 | 0.05 (0.04 to 0.06) |
| inertia of consumer fuel prices (`rho_e`) | 0.50 | 0.86 (0.74 to 0.96) |

## Scenarios

[MODEL] Deviation from baseline in percent (100 times the log deviation), posterior median; 10th to 90th percentile in brackets for the first-year average (for consumer prices, the fourth quarter). Other foreign variables stay at baseline. The euro scenario is a 10 percent fall of the euro's own effective rate, which moves Finland's effective rate by 0.52 times as much. The ECB scenario raises the rate by one percentage point, fading by a fifth each quarter. The energy scenario lasts four quarters. The market-share and government scenarios are one shock of the stated size in the first quarter, which then fades slowly at the estimated rate. The world demand, euro, ECB and energy paths are sequences of surprises: in each quarter people expect the foreign variables to follow their usual dynamics, not the path imposed.
| Scenario | GDP, first year | GDP, third year | GDP, tenth year | Exports, first year | Imports, first year | Consumer prices after four quarters |
| --- | --- | ---: | ---: | --- | --- | --- |
| World demand 1 percent lower, lasting | -0.43 (-0.47 to -0.39) | -0.71 | -0.63 | -0.99 (-1.00 to -0.99) | -0.62 (-0.67 to -0.58) | -0.11 (-0.16 to -0.08) |
| Euro 10 percent weaker, lasting | 1.08 (0.80 to 1.26) | 2.15 | 1.61 | 1.87 (1.05 to 2.47) | 1.38 (0.98 to 1.67) | 0.90 (0.77 to 1.06) |
| ECB rate one point higher | -0.60 (-0.71 to -0.50) | -0.79 | 0.09 | 0.00 (0.00 to 0.01) | -0.73 (-0.85 to -0.62) | -0.05 (-0.11 to -0.01) |
| Energy price 20 percent higher | -0.11 (-0.18 to -0.06) | -0.08 | 0.01 | -0.02 (-0.03 to -0.01) | -0.18 (-0.25 to -0.12) | 0.11 (0.00 to 0.20) |
| Export market share 5 percent lower at first, fading | -1.56 (-1.70 to -1.41) | -1.71 | -0.89 | -4.90 (-4.99 to -4.74) | -2.40 (-2.56 to -2.20) | -0.20 (-0.31 to -0.12) |
| Government consumption up 1 percent of GDP at first, fading | 0.94 (0.89 to 0.99) | 0.71 | 0.14 | 0.00 (-0.01 to 0.00) | 0.37 (0.34 to 0.41) | 0.07 (0.04 to 0.11) |

## Forecast accuracy

[MODEL] Mean absolute scaled error of the DSGE relative to the BVAR (`B1-CPB-L2`) on the same forecasts, 54 origins from `2013Q1` to `2026Q2`; below one means that the DSGE is more accurate. Coverage is the share of outcomes inside each model's 80 percent band. The DSGE is re-estimated at every origin. Both models' bands include parameter uncertainty; the DSGE's comes from a normal approximation around the posterior mode and leaves out trend growth rates and the foreign block, which are held at their estimates.
| Variable | Quarters ahead | DSGE error / BVAR error | Coverage DSGE | Coverage BVAR |
| --- | --- | ---: | ---: | ---: |
| Export volume | 1 to 2 | 0.97 | 90 | 93 |
| Export volume | 3 to 5 | 1.06 | 94 | 97 |
| Export volume | 6 to 13 | 0.94 | 99 | 100 |
| Import volume | 1 to 2 | 1.03 | 79 | 91 |
| Import volume | 3 to 5 | 1.06 | 77 | 91 |
| Import volume | 6 to 13 | 1.09 | 81 | 96 |
| Export price | 1 to 2 | 1.05 | 68 | 76 |
| Export price | 3 to 5 | 1.04 | 63 | 69 |
| Export price | 6 to 13 | 0.99 | 62 | 64 |
| Import price | 1 to 2 | 1.01 | 78 | 69 |
| Import price | 3 to 5 | 1.06 | 72 | 71 |
| Import price | 6 to 13 | 0.98 | 71 | 70 |

[MODEL] The DSGE is more accurate in 4 of 12 groups; the geometric mean of the ratios is 1.02.

## Forecast from the latest quarter

[MODEL] Change from `2026Q3` to `2029Q4`, percent; medians.
| Variable | DSGE | BVAR |
| --- | ---: | ---: |
| Export volume | 12.0 | 11.5 |
| Import volume | 9.0 | 9.1 |
| Export price | 5.4 | 3.8 |
| Import price | 11.5 | 4.9 |
| GDP | 5.1 | not a target |

## What the weakly identified choices matter

[MODEL] The model re-estimated (posterior mode) with one parameter fixed at the 5th or 95th percentile of its prior, and with real rigidity, which makes prices and wages respond to costs by one sixth of the usual amount at a given stickiness. Log-likelihood; implied average duration of prices and wages in quarters; scenario effects in percent.
| Case | Log-likelihood | Price duration | Wage duration | World demand: GDP, third year | Euro: exports, first year | Euro: imports, first year | Euro: consumer prices after four quarters |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| As estimated | 4987.3 | 16 | 27 | -0.73 | 1.97 | 1.47 | 0.93 |
| Export price elasticity low | 4987.3 | 16 | 27 | -0.73 | 1.97 | 1.47 | 0.93 |
| Export price elasticity high | 4982.5 | 16 | 27 | -0.66 | 2.08 | 1.59 | 0.98 |
| Import elasticity low | 4987.2 | 16 | 27 | -0.73 | 1.97 | 1.45 | 0.93 |
| Import elasticity high | 4987.3 | 16 | 27 | -0.69 | 1.97 | 1.50 | 0.93 |
| Labour supply: inverse elasticity low | 4987.4 | 16 | 30 | -0.72 | 1.96 | 1.47 | 0.94 |
| Labour supply: inverse elasticity high | 4987.2 | 16 | 26 | -0.73 | 1.98 | 1.47 | 0.92 |
| Real rigidity in prices and wages | 4987.4 | 7 | 12 | -0.73 | 1.97 | 1.47 | 0.92 |

- [INTERP] The import elasticity and labour supply can take values far apart at almost the same fit, and the scenario results hardly change with them. The export elasticity matters more: a high value fits worse and makes the effect of the euro larger.
- [INTERP] With real rigidity the model fits equally well with much shorter price and wage durations and gives nearly the same scenario results. The data therefore speak for a weak response of prices and wages to costs, not for the literal durations.

## Interpretation

- [INTERP] After a lasting fall in world demand domestic costs fall and competitiveness improves, as intended, but only a small part of the lost GDP is regained within ten years. [MODEL] GDP is -0.71 percent from baseline in the third year and -0.63 in the tenth. [INTERP] A likely reason for the slow recovery is that estimated prices and wages are very sticky; this was not isolated in a separate run.
- [MODEL] Foreign shocks explain 77 percent of the model's forecast-error variance for exports 13 quarters ahead, 81 percent for GDP, 77 for imports and 94 for import prices. The shares leave out the timing noise in published volumes and the statistical discrepancy in GDP.
- [INTERP] The effect of the euro on consumer prices is gradual but still on the high side. [MODEL] A 10 percent fall of the euro raises consumer prices by 0.90 percent after four quarters. [INTERP] A published study of euro area consumer prices finds less than half of that (https://econpapers.repec.org/RePEc:zbw:zewdip:877). In this model the same fall of the euro moves Finland's effective rate less than the euro's own, which makes the gap larger than it looks. [MODEL] In the first year import prices rise by 2.7 percent and GDP by 1.08 percent. [INTERP] The GDP effect is also large; the ECB rate does not respond in this scenario, and in reality it could.
- [MODEL] A 20 percent rise in energy prices for a year raises consumer prices by 0.11 percent after four quarters (0.00 to 0.20). [INTERP] The effect is small and its size uncertain, because fuel is a small share of consumption and the data favour a slow response of the fuel price. Fuel duties, shortages and other energy such as electricity are not modelled.
- [INTERP] As a forecaster of trade the model is about level with the BVAR, not better: it does well on export volumes further ahead and worse on import volumes at every horizon. The BVAR remains the forecast; this model is for scenarios and for explaining it.
- [INTERP] The DSGE's 80 percent bands for prices are too narrow at every horizon (coverage table above), so its uncertainty about prices should be read as a lower bound. Uncertainty about the estimated parameters is included; trend growth rates and the foreign block are held fixed, which may be part of the reason. The BVAR's price bands are also too narrow.
- [INTERP] The two models disagree most on import prices: [MODEL] the DSGE has them rising 11.5 percent to `2029Q4`, the BVAR 4.9. The model's input series for the foreign price of Finland's imports, constructed from world trade prices and exchange rates (`findsge/data.py`), rises 8.4 percent from `2025Q4` to `2026Q2`. [INTERP] The DSGE treats the foreign increase as permanent and passes the rest of it on slowly. If the increase reverses, its import-price forecast is too high.

## Choices flagged for review

- [INTERP] The structure was chosen on the full sample, including a sticky retail price for imported goods, timing noise in the trade volumes and a constant markup in export prices. The backtest is therefore not a blind test of the structure, and no significance tests are reported.
- [INTERP] For habit, price and wage stickiness, price indexation, investment costs and the export elasticity the priors are those of the Bank of Finland's Aino 2.0; the prior for the import elasticity is centred close to one, as Aino assumes between domestic and imported consumer goods, the one for the energy share on Aino's oil share, and the rest are project choices (`findsge/model.py`). Aino's estimates are not used as priors, because its Finnish sample overlaps with this one (https://publications.bof.fi/bitstream/10024/47826/2/BoF_DP_1616.pdf).
- [INTERP] The long-run import elasticity is barely identified by the data, so its estimate leans on the prior. First-year scenario results hardly depend on it (sensitivity table above); effects of import prices many years ahead do more.
- [MODEL] The estimated habit is 0.97. [INTERP] That is close to Aino's estimate (https://publications.bof.fi/bitstream/10024/47826/2/BoF_DP_1616.pdf), but it means that households that can borrow adjust their spending to interest rates only slowly.
- [INTERP] Taxes, transfers, banks, housing and public employment are left out, and hand-to-mouth households consume their labour income. The government scenario has no financing side.
- [INTERP] The euro scenario holds foreign prices, foreign demand and the ECB rate fixed; the ECB scenario holds the euro and foreign demand fixed, so it leaves out the channels through which a rate change would reach exports. The two shocks may come together in practice, which neither scenario shows. [MODEL] In the model the ECB rate has an autoregressive coefficient of 0.97. [INTERP] People therefore expect a rise to last much longer than the imposed path, and the ECB scenario overstates the effect of a rise that is known to fade quickly.
- [INTERP] The four chains agree closely but not perfectly (split R-hat above); longer chains would make the medians and bands more precise.

## Data gaps

- [INTERP] At the forecast origin's cut-off the project's release-lag rule leaves out the last quarter of the world trade, foreign price and energy series, and the Kalman filter treats them as missing. For the domestic series the three worst pandemic quarters are treated as missing, but forecasts made in them start from the published level, so they carry the slump forward.
- [INTERP] The backtest starts one quarter later than the BVAR's, because under the project's three-year publication lag no input-output table is available before that. The data are today's vintage, not the figures available at each origin.
- [INTERP] The operational folder `quarterly_dsge/` uses fixed publication delays instead and so sees that quarter of world trade.
- [INTERP] The solution was not cross-checked in Dynare, which is not available here. The solver is tested against analytical cases.

## Sources

- [INTERP] Aino 2.0, the Bank of Finland's model, also estimates very high habit persistence. It describes the pass-through of exchange rates to import prices as low. Source: https://publications.bof.fi/bitstream/10024/47826/2/BoF_DP_1616.pdf
> The posterior mean of the parameter measuring the degree of external consumption habits is estimated to be very high (0.95).
> The exchange rate pass-through is therefore quite low in Finland, as only 23% of an exchange rate movement is passed through to the price of imported goods.
- [INTERP] A study of the euro's exchange rate finds a smaller effect on euro area consumer prices than this model finds for Finland. Source: https://econpapers.repec.org/RePEc:zbw:zewdip:877
> We find that in response to a ten percent depreciation of the euro nominal effective exchange rate index, the HICP tends to increase by 0,4 percent after 12 months. The total effect amounts to 0,8 percent and the adjustment of consumer prices is completed after three years.

## Recheck

`python findsge/report.py` then `python findsge/write_note.py`.
