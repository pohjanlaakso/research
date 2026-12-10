---
title: Which models should forecast Finland's trade: literature review
question: Which forecasting models does the literature use for national exports and imports, how do they compare with recent methods, and which should we run?
author: Claude (claude-opus-5-5)
created: 2026-12-10
status: draft
series: []        # series IDs from data/series.toml used in this note
results: []       # result IDs from results/results.json cited in this note
---

# Which models should forecast Finland's trade: literature review

<!--
How to write this note (comments are not linted; delete them when done):

Every statement that carries a number, a date or a citation starts with a label,
and the label covers the text after it until the next label or the end of the
paragraph / list item / table:

  [OBS]    observed data: a published figure, or a mechanical transform of one
           (level, yoy_pct, diff) recorded in results/results.json with kind "observed"
  [MODEL]  model output: anything estimated, forecast, simulated or fitted,
           recorded with kind "model"
  [INTERP] interpretation: your reading of the above. It may restate numbers
           already backed above; it never introduces a new one.

Numbers come only from results/results.json (datalayer.record). URLs only with a
Source / Retrieved / quote block in notes/evidence/. Headings are not labelled,
but any number or year in them still has to be backed.

Before finishing: claim linter, verifier, scripts/log_claims.py (see CLAUDE.md).
-->

## Question

Which forecasting models does the literature use for national exports and imports,
how do they compare with recent methods, and which should we run for Finland's
quarterly export and import volumes and values?

## How the first indicator proposal was made

- [INTERP] The first indicator proposal (direct ADL regressions per horizon) was not
  derived from a documented literature search. Claude chose it as a familiar,
  simple design and wrote it up without citing comparisons of alternatives. That is
  the gap this review closes: every model class below is tied to a source that was
  downloaded and quoted, and the recommendation follows from what those sources
  report and from the shape of our own problem.

## What was read

- [OBS] Downloaded and read, through the approved-sites workflow of the private
  research-sources repository: the ECB nowcasting toolbox paper
  (https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp3004~3ce9d0d8ca.en.pdf), the ECB
  machine-learning world trade nowcast
  (https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp2836~6b34f0492c.en.pdf), the ECB
  paper on VARs with pandemic observations
  (https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp2461~fe732949ee.en.pdf), the ECB
  paper on competitiveness indicators in export equations
  (https://www.ecb.europa.eu/pub/pdf/scpwps/ecbwp833.pdf), the Norges Bank overview of
  mixed-frequency methods
  (https://www.norges-bank.no/contentassets/5f6ee92052ad49918658826720a8bed9/norges_bank_working_paper_2013_06.pdf),
  the Bundesbank comparison of MIDAS and bridge equations
  (https://www.bundesbank.de/resource/blob/703856/08713df26804d95c5fc4e0a94d18bada/472B63F073F071307366337C94F8C870/2014-10-21-dkp-26-data.pdf),
  the Cleveland Fed paper on outlier-robust Bayesian VARs
  (https://www.clevelandfed.org/-/media/project/clevelandfedtenant/clevelandfedsite/publications/working-papers/2021/wp2102r.pdf),
  the Macroeconomic Random Forest paper (https://arxiv.org/pdf/2006.12724), the
  forecast combination review (https://arxiv.org/pdf/2205.04216), the zero-shot
  foundation model evaluation (https://arxiv.org/pdf/2506.15705) and the WTO trade
  forecasting paper (https://www.wto.org/english/res_e/reser_e/ersd200605_e.pdf).

## The standard toolkit

- [OBS] The WTO paper builds time-series models for short-term trade forecasts, with
  a focus on import growth, and concludes that time-series forecasts have a lot to
  offer compared with more information- and resource-intensive approaches (https://www.wto.org/english/res_e/reser_e/ersd200605_e.pdf).
  [INTERP] We read this as support for keeping the current univariate ensemble as the
  benchmark that any indicator model has to beat.
- [OBS] The ECB export-equation paper bases the export equation on the
  imperfect-substitutes model (export volumes driven by foreign demand and by price
  competitiveness, measured by alternative cost and price competitiveness measures),
  estimated as a single-equation error correction model. It searches for the
  indicator that best explains and helps forecast exports and finds little evidence
  that one indicator consistently outperforms the others. In its forecast comparison,
  errors grow only modestly with the horizon when the drivers are known, but rise
  steeply when foreign demand and the real exchange rate have to be forecast too
  (https://www.ecb.europa.eu/pub/pdf/scpwps/ecbwp833.pdf).
- [OBS] The Norges Bank paper gives an overview of the most common mixed-frequency
  techniques (bridge equations, MIDAS regressions, mixed-frequency factor models, and
  state-space system approaches that jointly model the target and the indicators), reports that mixed-frequency data matter and that bridge
  equations are still very common in central banks (https://www.norges-bank.no/contentassets/5f6ee92052ad49918658826720a8bed9/norges_bank_working_paper_2013_06.pdf). The Bundesbank comparison
  explains that MIDAS is a direct multi-step tool, whereas bridge equations rely on
  iterated forecasts (https://www.bundesbank.de/resource/blob/703856/08713df26804d95c5fc4e0a94d18bada/472B63F073F071307366337C94F8C870/2014-10-21-dkp-26-data.pdf).
- [OBS] The ECB toolbox supports what it calls the three most prominent model classes
  for nowcasting: dynamic factor models, large Bayesian VARs and combinations of small
  bridge equations. It notes that which class wins depends on the context, that plain
  OLS with many regressors forecasts poorly, and that dynamic factor models have also
  been used to nowcast world trade. Its BVAR stacks the monthly indicators as several
  quarterly series and uses a Minnesota and a sum-of-coefficients prior (https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp3004~3ce9d0d8ca.en.pdf).
- [OBS] On the pandemic quarters, the ECB VAR paper finds that dropping those
  observations when estimating a vector autoregression may be acceptable for the
  parameters but understates forecast uncertainty, and instead models the change in
  shock volatility: a scaling factor on the innovation variance takes separate values
  in the first pandemic periods and then decays
  (https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp2461~fe732949ee.en.pdf). The
  Cleveland Fed paper adds outlier states to stochastic volatility in Bayesian VARs,
  so that a spike does not have to be treated as persistent
  (https://www.clevelandfed.org/-/media/project/clevelandfedtenant/clevelandfedsite/publications/working-papers/2021/wp2102r.pdf).

## Recent methods

- [OBS] Machine learning for trade: the ECB world trade nowcast compares tree-based
  methods (random forest, gradient boosting) with regression-based ones (Macroeconomic
  Random Forest, linear gradient boosting). It finds the regression-based ones beat the
  tree-based ones and traditional linear and non-linear models, that tree-based
  methods have generally limited performance compared with plain OLS, and that a
  three-step chain of pre-selection (least angle regression), factor extraction
  (principal components) and Macroeconomic Random Forest beats a dynamic factor model.
  In the same paper an equally weighted pool of models did not improve forecast
  accuracy (https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp2836~6b34f0492c.en.pdf).
- [OBS] The Macroeconomic Random Forest keeps a linear macro equation and lets its
  coefficients vary through a random forest, which keeps it interpretable
  (https://arxiv.org/pdf/2006.12724).
- [OBS] A zero-shot evaluation of time-series foundation models (no fine-tuning, each
  model purely univariate) on headline series including national GDP found that the
  Moirai variants beat persistence and ARIMA at several horizons, but also small,
  systematic biases after shocks, which the authors say call for multivariate
  extensions (https://arxiv.org/pdf/2506.15705).
- [OBS] The forecast combination review presents combining as a way to avoid betting on
  a single best forecast, and reports Blanc and Setzer's explanation of why equal
  weights are often a good choice in practice (https://arxiv.org/pdf/2205.04216).

## Assessment for our problem

- [INTERP] The indicator papers read here are mainly about nowcasting: the toolbox
  presents itself as a nowcasting toolbox, and the world trade paper nowcasts world
  trade, although its purpose goes beyond the current month (https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp3004~3ce9d0d8ca.en.pdf; https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp2836~6b34f0492c.en.pdf). Our targets run from the next quarter to the end of the third
  following year. Indicator models are therefore the right tool for the first
  quarters, while later quarters depend on where foreign demand and the exchange
  rate go, which is where the ECB export-equation paper finds errors rising
  steeply (https://www.ecb.europa.eu/pub/pdf/scpwps/ecbwp833.pdf). A single model class cannot serve both ends well, so the
  recommendation has two layers.
- [INTERP] Short horizons: a combination of small bridge equations on Finnish customs
  trade, prices and partner indicators, and a mixed-frequency dynamic factor model,
  both among the classes the ECB toolbox supports (https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp3004~3ce9d0d8ca.en.pdf). The three-step
  machine-learning chain is the most promising recent method for this layer and should
  run as a pre-registered challenger, not as the core, because our quarterly sample is
  short.
- [INTERP] Medium horizons: a quarterly Bayesian VAR in log levels with shrinkage
  priors and the ECB pandemic variance scaling
  (https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp2461~fe732949ee.en.pdf), jointly forecasting Finnish trade
  volumes and prices with foreign demand, the real exchange rate and industrial
  production. Alongside it, structural error-correction export and import equations
  whose drivers come either from the VAR or from published projections, so that each
  forecast can be explained as demand and price effects.
- [INTERP] Combination: equal weights within each horizon over the models that pass
  their pre-registered tests, with the current univariate ensemble kept as the
  benchmark every new model must beat. Foundation models are left for later: the
  evaluation read here used them univariate and found post-shock bias (https://arxiv.org/pdf/2506.15705).
- [INTERP] The full mathematics, assumptions, data mapping and the decisions that need
  Tatu's approval are in `docs/design/trade-models-v2.md`. Nothing is registered or
  coded until he approves it.

## Data gaps

- Not read: the import-intensity-adjusted demand paper, the Bank of Finland large BVAR
  papers for Finland and the IMF multi-region world trade factor model, because their
  downloads failed; and the Bank of England and OECD trade papers, because those sites
  have not been approved for downloads yet. None of their findings are used here.
- Quarterly Finnish domestic demand components, needed for a structural import
  equation, are not pinned in data/series.toml yet.
- Only one data vintage is pinned, so a real-time backtest is not possible; the
  backtest can only mimic publication lags on the latest vintage.

## Sources

- See the URLs above; quotes are in `notes/evidence/trade-forecasting-literature.md`.
