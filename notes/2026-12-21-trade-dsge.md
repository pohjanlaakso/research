---
title: Trade DSGE for Finland - long-run check of the BVAR baseline and trade scenarios
question: How close is the BVAR baseline to a structural long-run equilibrium, and how much do foreign demand, energy prices, the euro, competitors' prices, the ECB rate and wages move Finland's exports, imports and their prices?
author: Claude (claude-opus-5-5)
created: 2026-12-21
status: draft
series: [FI_QNA_EXP_Q, FI_QNA_IMP_Q, FI_QNA_DEMAND_Q, WORLD_CPB_WTM_M, EA_EUROSTAT_EURUSD_M, RATES_EUROSTAT_3M_Q, FI_EUROSTAT_NAQ_GDP_Q, FI_EUROSTAT_NAQ_EMP_Q, FI_NAIO_USE_BP_IMP_A, FI_NAIO_USE_BP_TOTAL_A, BIS_EER_WEIGHTS_BROAD]
results: [dsge.*]
---

# Trade DSGE for Finland: long-run check of the BVAR baseline and trade scenarios

## Question

How close is the BVAR baseline (`B1-CPB-L2`, origin `2026Q3`) to a structural long-run equilibrium, and how much do changes in foreign demand, energy prices, the euro, competitors' prices, the ECB rate and wages move exports, imports and their prices next quarter, in the first and second year and at the end of the forecast horizon?

## What was built

- [MODEL] A two-sector small open economy model of Finland in the euro area with imported intermediates, written out in `dsge/README.md`. It has 53 variables, 16 shocks and 16 observed series; 30 parameters are estimated, of which 11 belong to the trade block. Exports, imports, export prices and import prices have their own equations; GDP is the expenditure identity.
- [MODEL] Foreign variables (CPB foreign demand with BIS weights, competitors' and foreign export prices, energy, the euro-dollar rate, the ECB rate) form an exogenous block of AR(1) processes with correlated innovations. Import intensities come from the Eurostat use table for imports of 2023, the latest year the data layer's publication-lag rule allows at the origin.
- [MODEL] Bayesian estimation on quarterly data from `2000Q1` to `2026Q3`; 3000 posterior draws kept (acceptance rate 0.22); bands use 200 of them (the implausibility-index band every fourth of these). Forecast horizon 13 quarters (`2026Q4` to `2029Q4`), as the BVAR. Code: `dsge/`; tests: `tests/test_dsge.py`.

## Trade-block estimates

[MODEL] Posterior median with the 10th to 90th percentile; prior mean for comparison.
| Parameter | Meaning | Prior mean | Posterior median (10th to 90th) |
| --- | --- | ---: | --- |
| `eta_x` | export price elasticity | 1.00 | 0.45 (0.22 to 0.77) |
| `rho_x` | export adjustment (lag weight) | 0.70 | 0.15 (0.08 to 0.25) |
| `omega` | weight of own cost in the export price target | 0.50 | 0.48 (0.32 to 0.59) |
| `phi_x` | short-run pass-through, export price | 0.50 | 0.73 (0.55 to 0.88) |
| `phi_m` | short-run pass-through, import price | 0.50 | 0.32 (0.25 to 0.39) |
| `kappa_x` | error correction, export price | 0.10 | 0.04 (0.03 to 0.07) |
| `kappa_m` | error correction, import price | 0.10 | 0.04 (0.02 to 0.06) |
| `theta_e` | energy weight in import costs | 0.20 | 0.06 (0.04 to 0.09) |
| `sigma_m` | import substitution elasticity | 0.50 | 0.08 (0.03 to 0.16) |
| `rho_zx` | market-share shock persistence | 0.80 | 0.68 (0.53 to 0.81) |
| `rho_zm` | import-preference shock persistence | 0.80 | 0.88 (0.83 to 0.93) |

## How much of trade is driven from abroad

[MODEL] Share of the 13-quarter forecast-error variance due to the six foreign shocks, percent, posterior median (10th to 90th percentile).
| Variable | Foreign share |
| --- | --- |
| export volume | 71.9 (62.7 to 79.1) |
| import volume | 37.6 (29.2 to 47.0) |
| export price | 64.9 (54.2 to 76.0) |
| import price | 91.6 (85.7 to 94.7) |
| GDP volume | 61.0 (53.3 to 67.1) |

## Cross-check against the BVAR baseline

### Paths to the horizon end

[MODEL] Cumulative change from `2026Q3` to `2029Q4`, log points x 100: BVAR median and the DSGE's own unconditional mean forecast.
| Variable | BVAR | DSGE | BVAR minus DSGE |
| --- | ---: | ---: | ---: |
| export volume | 10.8 | 5.9 | 5.0 |
| import volume | 8.7 | 8.0 | 0.7 |
| export price | 3.7 | 5.3 | -1.6 |
| import price | 4.8 | 7.7 | -2.9 |

### Shocks the DSGE needs to reproduce the BVAR baseline

[MODEL] Standardised smoothed shocks over the BVAR horizon when only the four BVAR paths are imposed, in standard deviations of each shock. For comparison, the same statistic for the smoothed in-sample shocks with only these four series observed (like for like) and with all series observed.
| Shock | Mean over the horizon | Root mean square | In sample, four series observed | In sample, all observed |
| --- | ---: | ---: | ---: | ---: |
| export market share | 0.12 | 0.27 | 0.85 | 1.01 |
| import preference | -0.06 | 0.13 | 1.03 | 1.01 |
| export price | 0.00 | 0.05 | 0.77 | 1.00 |
| import price | -0.06 | 0.08 | 0.60 | 1.01 |

[MODEL] Implausibility index (mean squared standardised shock, all shocks): 0.009 over the BVAR horizon at the posterior mode, 0.009 (0.007 to 0.010) over posterior draws, against 0.2284 for the smoothed in-sample shocks with only the four series observed (ratio 0.039) and 0.904 with all series observed.

### Distance from the long-run targets

[MODEL] Gap between each trade variable and its error-correction target, percent (log points x 100), with the model conditioned on the BVAR path.
| Variable | At the origin | At the horizon end | In-sample standard deviation | In-sample quarters with a smaller gap (%) |
| --- | ---: | ---: | ---: | ---: |
| export volume | 0.41 | 0.79 | 5.77 | 7 |
| import volume | 3.62 | -0.65 | 5.02 | 5 |
| export price | 2.13 | 1.34 | 4.48 | 15 |
| import price | -2.51 | -0.38 | 4.07 | 8 |

## Scenarios

[MODEL] Deviation from the baseline, percent (net exports in percentage points of GDP), posterior median; last column the band for the average of quarters 1-4. The sum column adds the quarterly deviations. Foreign scenarios keep the other foreign variables at baseline, except the two "typical" scenarios, where they move as they typically do with the named one.

### Foreign demand 1% lower, permanently

[MODEL]
| Variable | next quarter | quarters 1-4 | quarters 5-8 | last quarter | sum, all quarters | quarters 1-4, 10th to 90th pct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| export volume | -0.85 | -0.96 | -1.01 | -1.01 | -12.88 | -0.98 to -0.92 |
| import volume | -0.24 | -0.30 | -0.39 | -0.47 | -4.98 | -0.32 to -0.28 |
| export price | 0.00 | 0.00 | -0.00 | -0.00 | -0.00 | -0.00 to 0.00 |
| import price | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | -0.00 to 0.00 |
| terms of trade | 0.00 | 0.00 | -0.00 | -0.00 | -0.00 | -0.00 to 0.00 |
| GDP volume | -0.28 | -0.33 | -0.41 | -0.48 | -5.27 | -0.35 to -0.31 |
| net exports, % of GDP | -0.24 | -0.26 | -0.25 | -0.21 | -3.15 | -0.27 to -0.25 |

### Energy price (USD) 20% higher for four quarters

[MODEL]
| Variable | next quarter | quarters 1-4 | quarters 5-8 | last quarter | sum, all quarters | quarters 1-4, 10th to 90th pct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| export volume | -0.02 | -0.03 | 0.00 | 0.01 | -0.07 | -0.06 to -0.01 |
| import volume | -0.05 | -0.07 | -0.02 | -0.02 | -0.46 | -0.12 to -0.03 |
| export price | 0.06 | 0.07 | -0.01 | -0.02 | 0.14 | 0.03 to 0.12 |
| import price | 0.53 | 0.61 | 0.15 | 0.08 | 3.55 | 0.38 to 0.81 |
| terms of trade | -0.46 | -0.53 | -0.16 | -0.11 | -3.45 | -0.71 to -0.34 |
| GDP volume | 0.02 | 0.02 | 0.00 | 0.01 | 0.12 | -0.00 to 0.04 |
| net exports, % of GDP | -0.16 | -0.18 | -0.05 | -0.03 | -1.08 | -0.25 to -0.12 |

### Euro 5% stronger against the dollar, permanently

[MODEL]
| Variable | next quarter | quarters 1-4 | quarters 5-8 | last quarter | sum, all quarters | quarters 1-4, 10th to 90th pct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| export volume | -0.88 | -0.94 | -0.83 | -0.63 | -10.44 | -1.59 to -0.48 |
| import volume | -0.18 | -0.28 | -0.42 | -0.49 | -5.18 | -0.52 to -0.07 |
| export price | -2.40 | -2.59 | -2.99 | -3.45 | -38.98 | -2.96 to -2.30 |
| import price | -2.32 | -2.65 | -3.35 | -4.07 | -43.38 | -2.92 to -2.35 |
| terms of trade | -0.08 | 0.04 | 0.32 | 0.56 | 3.85 | -0.42 to 0.45 |
| GDP volume | -0.45 | -0.54 | -0.64 | -0.70 | -8.18 | -0.74 to -0.35 |
| net exports, % of GDP | -0.37 | -0.31 | -0.12 | 0.10 | -1.60 | -0.51 to -0.11 |

### Competitors' and suppliers' export prices (USD) 5% higher, permanently

[MODEL]
| Variable | next quarter | quarters 1-4 | quarters 5-8 | last quarter | sum, all quarters | quarters 1-4, 10th to 90th pct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| export volume | 0.86 | 0.90 | 0.79 | 0.61 | 10.09 | 0.46 to 1.53 |
| import volume | 0.19 | 0.29 | 0.43 | 0.51 | 5.32 | 0.08 to 0.52 |
| export price | 2.49 | 2.67 | 3.06 | 3.48 | 39.73 | 2.39 to 3.06 |
| import price | 2.39 | 2.67 | 3.27 | 3.86 | 42.33 | 2.38 to 2.96 |
| terms of trade | 0.11 | 0.01 | -0.17 | -0.34 | -2.17 | -0.39 to 0.50 |
| GDP volume | 0.45 | 0.53 | 0.64 | 0.68 | 8.07 | 0.36 to 0.74 |
| net exports, % of GDP | 0.36 | 0.32 | 0.15 | -0.04 | 1.97 | 0.11 to 0.52 |

### ECB rate one percentage point higher for eight quarters

[MODEL]
| Variable | next quarter | quarters 1-4 | quarters 5-8 | last quarter | sum, all quarters | quarters 1-4, 10th to 90th pct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| export volume | -0.00 | -0.00 | -0.00 | -0.00 | -0.00 | -0.00 to 0.00 |
| import volume | -0.07 | -0.16 | -0.37 | -0.28 | -3.84 | -0.22 to -0.10 |
| export price | -0.00 | -0.00 | -0.00 | 0.00 | -0.00 | -0.00 to 0.00 |
| import price | 0.00 | 0.00 | 0.00 | -0.00 | 0.00 | -0.00 to 0.00 |
| terms of trade | -0.00 | -0.00 | -0.00 | 0.00 | -0.00 | -0.00 to 0.00 |
| GDP volume | -0.06 | -0.13 | -0.29 | -0.23 | -3.02 | -0.17 to -0.08 |
| net exports, % of GDP | 0.03 | 0.06 | 0.15 | 0.11 | 1.52 | 0.04 to 0.09 |

### Wages 1% higher on impact (one-off wage shock)

[MODEL]
| Variable | next quarter | quarters 1-4 | quarters 5-8 | last quarter | sum, all quarters | quarters 1-4, 10th to 90th pct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| export volume | -0.09 | -0.12 | -0.14 | -0.13 | -1.76 | -0.25 to -0.05 |
| import volume | 0.01 | 0.03 | 0.07 | 0.07 | 0.74 | -0.01 to 0.07 |
| export price | 0.25 | 0.30 | 0.33 | 0.33 | 4.16 | 0.16 to 0.44 |
| import price | -0.00 | -0.00 | 0.00 | 0.00 | 0.00 | -0.00 to 0.00 |
| terms of trade | 0.25 | 0.30 | 0.33 | 0.33 | 4.16 | 0.16 to 0.44 |
| GDP volume | -0.02 | -0.02 | -0.02 | -0.03 | -0.28 | -0.05 to 0.01 |
| net exports, % of GDP | 0.05 | 0.05 | 0.03 | 0.02 | 0.43 | 0.01 to 0.09 |

### Energy price 20% higher for four quarters, other foreign variables moving as they typically do

[MODEL]
| Variable | next quarter | quarters 1-4 | quarters 5-8 | last quarter | sum, all quarters | quarters 1-4, 10th to 90th pct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| export volume | 0.91 | 0.86 | -0.05 | -0.01 | 3.21 | 0.79 to 0.95 |
| import volume | 0.20 | 0.22 | 0.05 | 0.02 | 1.20 | 0.13 to 0.28 |
| export price | 0.49 | 0.55 | 0.08 | 0.02 | 2.65 | 0.49 to 0.62 |
| import price | 0.95 | 1.12 | 0.30 | 0.15 | 6.64 | 0.91 to 1.31 |
| terms of trade | -0.47 | -0.57 | -0.22 | -0.14 | -4.00 | -0.73 to -0.38 |
| GDP volume | 0.35 | 0.37 | 0.07 | 0.04 | 1.99 | 0.34 to 0.42 |
| net exports, % of GDP | 0.11 | 0.05 | -0.12 | -0.06 | -0.63 | -0.01 to 0.13 |

### Euro 5% stronger, other foreign variables moving as they typically do

[MODEL]
| Variable | next quarter | quarters 1-4 | quarters 5-8 | last quarter | sum, all quarters | quarters 1-4, 10th to 90th pct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| export volume | 0.05 | 0.06 | 0.13 | 0.19 | 1.64 | -0.16 to 0.22 |
| import volume | 0.05 | 0.03 | 0.03 | 0.04 | 0.41 | -0.04 to 0.10 |
| export price | -0.85 | -0.76 | -0.78 | -0.91 | -10.55 | -0.88 to -0.65 |
| import price | -0.82 | -0.77 | -0.89 | -1.11 | -11.94 | -0.88 to -0.67 |
| terms of trade | -0.03 | 0.01 | 0.11 | 0.20 | 1.33 | -0.14 to 0.14 |
| GDP volume | -0.03 | -0.03 | -0.03 | -0.02 | -0.36 | -0.11 to 0.03 |
| net exports, % of GDP | -0.04 | -0.00 | 0.07 | 0.12 | 0.83 | -0.07 to 0.07 |

## Interpretation

- [MODEL] To reproduce the four BVAR trade paths the DSGE needs shocks with a root mean square of 0.27 standard deviations for export market share and 0.13 for import preference, against 0.85 and 1.03 in sample when the same four series are observed. The implausibility index is 0.009, against 0.2284 in sample on the same footing. Conditioning on the BVAR paths also moves the DSGE's foreign demand: at the end of the horizon it is 4.13 percent above the DSGE's own forecast. [INTERP] The BVAR baseline sits comfortably inside the DSGE's structure, partly because the DSGE reads some of the BVAR's export strength as stronger foreign demand rather than as trade shocks. Part of the small-shock result is mechanical: a median forecast path is smooth, so any sensible mean path needs small shocks. The check therefore says that the direction and pace of the BVAR paths need no unusual trade behaviour, not that their uncertainty is right.
- [INTERP] At the horizon end the trade variables are close to their error-correction targets: the export-volume gap is 0.79 percent against an in-sample standard deviation of 5.77, and only 7 percent of in-sample quarters had a smaller gap. The same holds for both prices (table above). In this sense the BVAR's long-run paths are consistent with an equilibrium model. Imports have no separate adjustment lag in the model, so their "gap" is the import-preference shock state scaled by the share of final-demand imports (one minus the intermediate share), the part of imports the drivers do not explain; it is small at the horizon end too.
- [INTERP] The BVAR is more optimistic than the DSGE's own forecast about export volumes (10.8 against 5.9 log points to `2029Q4`), but almost all of that gap opens in the first forecast quarter: [MODEL] the BVAR has exports rising 5.04 log points in `2026Q4` against -0.37 in the DSGE, and from then to `2029Q4` BVAR growth minus DSGE growth is -0.45 points. To match the rebound the DSGE needs an export market-share shock of 0.89 standard deviations in the first quarter, the largest market-share shock over the horizon. [INTERP] So the two models agree on the medium-term pace of exports and disagree only on the size of the rebound in `2026Q4`, which is a nowcasting question rather than a long-run one.
- [INTERP] On prices the order is reversed and the gap builds up over time: [MODEL] the first-quarter changes are nearly identical (import prices 0.97 in the BVAR, 0.98 in the DSGE), and from then to `2029Q4` BVAR growth minus DSGE growth is -2.9 points for import prices and -1.6 for export prices. The export- and import-price shocks the DSGE needs to match the BVAR paths are small (table above). [INTERP] So the gap reads as the BVAR expecting slower price growth than the DSGE's own forecast, which returns growth to its in-sample mean (`dsge/README.md`, section 2), not as a break with the pricing equations.
- [INTERP] Exports are driven mostly from abroad (71.9 percent of the forecast-error variance at the horizon), import prices almost entirely (91.6 percent), import volumes much less (37.6 percent), so domestic shocks account for most of the variation in import volumes.
- [INTERP] Scenario rules of thumb at the posterior median: 1 percent lower foreign demand changes export volumes by -0.96 percent in the first year (one-for-one in the long run, as the model imposes), and imports by -0.30 percent (all scenario figures are signed deviations from baseline). A 5 percent stronger euro changes euro export and import prices by -2.59 and -2.65 percent in the first year and export volumes by -0.94 percent. A 20 percent energy-price rise changes import prices by 0.61 percent in the first year when other foreign variables are held, and by 1.12 percent when they move as they typically do with energy. The ECB rate reaches trade only through domestic demand: a one-point rise changes imports by -0.37 percent in the second year and leaves exports unchanged.
- [INTERP] The ceteris-paribus and "typical co-movement" versions of the same shock can differ in sign (export volumes in the energy scenario: -0.03 against 0.86 percent in the first year). [MODEL] The typical version moves the other foreign variables with energy as in the estimated covariance of foreign innovations; the paths of those other variables are not recorded. [INTERP] The sign change suggests that in the sample energy-price rises came with stronger foreign demand or prices. Which version answers a question depends on whether the energy shock is meant as a supply shock or as part of a world boom.
- [MODEL] Comparing the first and last third of the kept draws (batch-means standard errors), the largest z statistic is 2.64 and 1 of the parameters has a value above 2. [INTERP] The posterior chain looks settled: that is about what chance alone gives across this many parameters.

## Choices flagged for review

- [MODEL] At the origin's cut-off the four CPB-based foreign series are missing for `2026Q3` itself; the Kalman filter skips them, so the last quarter is estimated from the other observables.
- [INTERP] Priors are project choices, weakly informative, not taken from a paper; several trade-block estimates end far from their prior means (table above).
- [INTERP] The model has more shocks and estimated parameters than the proposal's rough count (see What was built): one shock per observed domestic series and a GDP measurement error were needed for a non-singular likelihood, and the domestic demand persistence and sensitivity parameters were estimated rather than calibrated.
- [INTERP] Trade prices follow hybrid curves (short-run pass-through plus error correction to a cost-based target) instead of pure Calvo pricing. A pure Calvo version was tried during the build and dropped; that run is not kept, so no recorded result backs the choice.
- [INTERP] The foreign block is a set of independent AR(1)s in growth rates (the ECB rate in levels) with correlated innovations, so a scenario on one foreign variable does not move expected future values of the others. A full foreign VAR is not used, so that a scenario on the ECB rate cannot move import prices through lagged correlations, which would not be a structural channel.
- [INTERP] Scenarios are imposed as sequences of unanticipated shocks. Anticipated paths were not run; with forward-looking price equations their effects could differ.
- [MODEL] The discount factor is set to one, the model's rule when the in-window mean real rate (recorded as `dsge.calib.rbar`) is negative; the pandemic quarters are missing for domestic series; GDP carries a measurement error that absorbs the gap between GDP and the modelled expenditure components (inventories and the statistical discrepancy).
- [INTERP] Foreign demand is exogenous, so no export price affects it; export prices relative to competitors' prices move export volumes through the price elasticity.
- [INTERP] The DSGE is not a registered forecasting competitor and none of its numbers enter the forecast report; it is a cross-check and a scenario tool. A Dynare cross-check of the solution was not done (no MATLAB or Octave in the environment); the solver is tested against analytical cases instead.

## Literature the design draws on

- [INTERP] Finnish DSGE models for comparison: the Bank of Finland's Aino 2.0 (https://econpapers.repec.org/RePEc:bof:bofrdp:2016_016), Aino 3.0, a small open economy DSGE model of the Finnish economy (https://econpapers.repec.org/RePEc:bof:bofrdp:2020_009), and an estimated Finnish model with a banking sector (https://hdl.handle.net/10419/344111).
- [INTERP] Imports as intermediate inputs (https://econpapers.repec.org/RePEc:nbr:nberwo:8175); import-intensity-adjusted demand (https://ideas.repec.org/a/aea/aejmac/v5y2013i3p118-51.html) and its euro-area follow-up (https://econpapers.repec.org/RePEc:imf:imfwpa:2025/140).
- [INTERP] Small open economy and two-sector structure: a small open economy Calvo model (https://econpapers.repec.org/RePEc:oup:restud:v:72:y:2005:i:3:p:707-734), an open-economy model with nominal and real frictions (https://ideas.repec.org/p/hhs/rbnkwp/0179.html), a tradable and non-tradable model for a euro-area member (https://www.um.edu.mt/library/oar//handle/123456789/33247), and sectoral price rigidity (http://www.ecb.europa.eu/events/pdf/conferences/mpimphet/Ortega_Rebei.pdf).
- [INTERP] An estimated structural model of Canada could not match the influence of foreign shocks found in reduced-form studies (https://econpapers.repec.org/RePEc:nbr:nberwo:14547), while a small micro-founded model did match them (https://econpapers.repec.org/RePEc:upf:upfgen:1211). This is one reason the foreign block here is a reduced-form process.
- [INTERP] Pricing currency and pass-through: a model nesting DCP, producer-currency (PCP) and local-currency (LCP) pricing (https://doi.org/10.24149/gwp368) and time-varying euro-area pass-through (https://doi.org/10.2866/743801).
- [INTERP] Conditioning a DSGE on outside forecasts and the implausibility index: judgement-conditioned DSGE forecasts (https://ideas.repec.org/p/nzb/nzbdps/2008-10.html); conditional forecasting on policy paths (https://econpapers.repec.org/RePEc:fip:fednsr:554).
- [INTERP] Projection models for comparison: the NAWM version designed for Eurosystem projection exercises (https://econpapers.repec.org/RePEc:ecb:ecbwps:2008944), and the semi-structural ECB-MC (https://econpapers.repec.org/RePEc:ecb:ecbwps:20253119) and IMF G3MOD (https://econpapers.repec.org/RePEc:imf:imfwpa:2024/254).
- [INTERP] DSGE and BVAR forecasting: DSGE priors for VARs (https://econpapers.repec.org/RePEc:ier:iecrev:v:45:y:2004:i:2:p:643-673), open-economy DSGE fit against empirical models (http://www.riksbank.se/upload/WorkingPapers/wp_190revised.pdf), no single best method (https://econpapers.repec.org/RePEc:cpr:ceprdp:9576) and calibration of DSGE against BVAR densities (https://mpra.ub.uni-muenchen.de/62405/1/MPRA_paper_62405.pdf).
- [INTERP] Excess demand absorbed by the trade balance in the tradable sector (http://real.mtak.hu/34063/1/WP_2015_11_potential_output_1_u.pdf); structural breaks in the trade-to-GDP relationship (https://doi.org/10.24149/gwp275).

## Data gaps

- [INTERP] Employment and hours are not modelled; wages are compensation per employee.
- [INTERP] No quarterly series for competitors' unit labour costs or partner prices by industry; the competitor price is the CPB export price index weighted as the BVAR's foreign demand.
- [MODEL] Import intensities are those of one input-output year (2023), the latest the publication-lag rule allows at the origin.
- [MODEL] The pandemic quarters `2020Q2` to `2020Q4` are treated as missing for the domestic series.

## Sources

Evidence quotes: `notes/evidence/dsge-trade-model.md`. Literature search and screening log: `dsge/literature/`.
