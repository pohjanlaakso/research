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

Which forecasting models do central banks and international bodies use for national
exports and imports (the industry standard), how do they compare with state-of-the-art
methods, and which should we run to make our forecasts of Finland's quarterly export
and import volumes and values clearly better than the current univariate ensemble?

## How the review was done

- [INTERP] The first indicator proposal was not derived from a documented literature
  search, and the hand-picked first set was too small. This version follows a fixed
  protocol (`docs/literature/protocol.md`): fixed queries run over the sites Tatu
  approved, a title screen, a full-text screen, reason codes for every exclusion, and
  for every included paper its model class, target, finding and a short verbatim
  quote (the finding where the text states one in a short span, otherwise the
  paper's aim), matched by script against the text downloaded to Tatu's private
  sources repository. The counts, and every included and excluded
  paper, are in `docs/literature/screening.csv`. Each included paper is tagged
  standard (in routine use at central banks and international bodies), frontier
  (machine learning, neural networks, foundation models, new data sources), or both
  when it compares the two groups head to head.
- [INTERP] The comparison below asks the same questions of both groups: what wins in
  the first quarters, what wins one to three years out, how trade demand should be
  specified, how shocks and uncertainty are handled, how to combine models, and what
  works with short samples in small open economies. Statements about a paper are
  what the paper reports; the verdicts and the recommendation are our
  interpretation.

## Comparison: the first quarters (nowcasts and short horizons)

- [OBS] Standard. For the world economy, an ECB comparison finds that all
  methods beat a simple benchmark at short horizons and that factor models
  perform best (https://www.ecb.europa.eu/pub/pdf/scpwps/ecbwp1059.pdf). A second ECB paper finds direct forecasts of world
  trade beat bottom-up approaches that aggregate country forecasts, with factor models rather accurate
  (https://www.ecb.europa.eu/pub/pdf/scpwps/ecbwp882.pdf). For euro area trade, a factor model needs macro variables to give
  accurate short-term trade forecasts (https://www.federalreserve.gov/econresdata/feds/2015/files/2015013pap.pdf).
  For GDP, bridging with factors beats traditional bridge equations (https://www.ecb.europa.eu/pub/pdf/scpwps/ecbwp949.pdf),
  and the GDPNow model combines bridge equations with a factor-model approach and
  beats statistical benchmarks (https://fraser.stlouisfed.org/files/docs/historical/frbatl/wp/frbatl_wp_2014-07.pdf). A Bayesian
  dynamic factor model with time-varying trend growth, volatility and fat tails beats
  benchmark models and surveys (https://www.ecb.europa.eu/press/conferences/shared/pdf/20210615_11th_cft/Petrella_paperT7.pdf).
- [OBS] Frontier. On world trade, a three-step chain of pre-selection, factor
  extraction and a Macroeconomic Random Forest beats an elastic net, a
  principal-components regression and a dynamic factor model; regression-based learners,
  linear gradient boosting among them, beat tree-based ones, and plain tree-based
  methods do poorly
  (https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp2836~6b34f0492c.en.pdf). Two papers find long short-term
  memory networks beat dynamic factor models for global merchandise export values and
  volumes and services exports (https://arxiv.org/pdf/2106.08901), and, nowcasting with actual data vintages through
  the pandemic, in two-thirds of the variable and quarter pairs (https://arxiv.org/pdf/2203.11872). A
  comparison of nowcasting methods for US GDP ranks the LSTM and the Bayesian
  VAR best (https://arxiv.org/pdf/2205.03318). A boosting procedure with both linear and tree base
  learners is proposed because tree boosting is inefficient in small samples where
  much of the signal is linear (https://arxiv.org/pdf/2605.09740).
- [INTERP] Verdict: in the first quarters the frontier has real, trade-specific
  evidence of gains over the standard dynamic factor model. The winners are
  the Macroeconomic Random Forest run on extracted factors, and LSTMs,
  while plain tree methods do poorly. The standard factor model is the benchmark these
  winners beat, and it stays the reference, so both belong in the short-horizon layer.

## Comparison: one to three years ahead

- [OBS] Standard. With Bayesian shrinkage, large unrestricted VARs can be handled and
  produce credible impulse responses
  (https://www.ecb.europa.eu/pub/pdf/scpwps/ecbwp966.pdf); a medium-large mixed-frequency BVAR is an attractive alternative
  to surveys at medium horizons, and whether it is run in levels or growth rates
  strongly influences its performance (https://www.chicagofed.org/~/media/publications/working-papers/2016/wp2016-05-pdf.pdf). Reduced-form VARs gain from a prior
  taken from a structural model (https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp2335~4b1503404b.en.pdf). The ECB's
  semi-structural multi-country model is the main reference for its staff
  projections and defines foreign demand as a weighted average of partners'
  import volumes (https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp3119~e5562a32b9.en.pdf). For exports, the ECB
  export-equation paper finds errors rise steeply once foreign demand and the real
  exchange rate must themselves be forecast (https://www.ecb.europa.eu/pub/pdf/scpwps/ecbwp833.pdf), and a
  Fed paper with separate trend and cyclical income elasticities improves export
  forecasts for about half of the countries it studies
  (https://www.federalreserve.gov/pubs/ifdp/2011/1030/ifdp1030.pdf).
- [OBS] Frontier. In a small open economy (Thailand, inflation), factor models win at
  short horizons and shrinkage regressions at longer ones, while Bayesian additive
  regression trees underperform across the board (https://arxiv.org/pdf/2509.14805). For Canadian
  inflation, ARIMA wins at the shortest horizon and tree ensembles at longer ones,
  while recurrent networks do well only at the shortest horizon, which the authors put
  down to overfitting on limited data (https://arxiv.org/pdf/2607.22453). A study of machine
  learning features finds nonlinearity is the main source of gains and the standard
  factor model the best regularisation (https://arxiv.org/pdf/2008.12477); a distributional study
  finds shrinkage essential and nonlinearity of limited help (https://arxiv.org/pdf/2510.11008).
  Plain trees and forests cannot extrapolate beyond the range they were trained on,
  unless paired with linear dynamics (https://arxiv.org/pdf/2103.01201). Time-series foundation
  models: only half of those tested are competitive with a simple autoregressive
  benchmark on a large US macro panel, but their errors are nearly orthogonal to
  econometric errors at short horizons, so a hybrid helps (https://arxiv.org/pdf/2407.00890);
  in a zero-shot test on series including national GDP, some foundation models beat
  classical baselines but showed bias after shocks (https://arxiv.org/pdf/2506.15705); on monthly
  commodity prices they overturn the belief that simple time-series methods win (https://arxiv.org/pdf/2601.06371). Real-time inflation
  forecasts from a general chat model were inaccurate and stale
  (https://www.frbsf.org/wp-content/uploads/wp2026-04.pdf). An economic agent-based model beat an autoregressive benchmark for OECD
  countries (https://arxiv.org/pdf/2409.18760).
- [OBS] For inflation in emerging economies, a simple average of the current and
  previous observations beats its standard competitors
  (https://www.dallasfed.org/~/media/documents/research/international/wpapers/2018/0338.pdf). Separately, on long-run data for ten macro variables across
  countries, simple autoregressive and frequency-domain models are reasonably well
  calibrated for horizons of decades (https://www.clevelandfed.org/-/media/project/clevelandfedtenant/clevelandfedsite/publications/working-papers/2024/wp2420.pdf).
- [INTERP] Verdict: one to three years out, the evidence favours the standard toolkit
  (shrinkage VARs, and trade equations driven by foreign demand and relative
  prices) over the frontier, and simple benchmarks stay hard to beat. Frontier gains there are mixed, sample-hungry or shown
  only for other variables. Our sample is short and our horizon long, so the
  frontier's role in this layer is a challenger, not the core.

## Comparison: how trade demand is specified

- [OBS] Import equations that weight demand components by their import content
  (import-intensity-adjusted demand) predict import changes better than equations on
  GDP (https://www.wto.org/english/res_e/reser_e/ersd201709_e.pdf). Trade-to-GDP relationships have structural breaks
  (https://fraser.stlouisfed.org/files/docs/historical/frbdal/workingpapers/frbdal_gwp_275.pdf), cyclical income elasticities exceed trend
  ones (https://www.federalreserve.gov/pubs/ifdp/2011/1030/ifdp1030.pdf), and the ECB defines foreign demand
  from partners' import volumes (https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp3119~e5562a32b9.en.pdf).
- [INTERP] Verdict: this is where the standard literature, not the frontier, offers
  the biggest specification gains for us. Our import equation should use
  import-intensity-adjusted demand, and our export equation partner-import-based
  foreign demand, with cyclical and trend effects kept apart.

## Comparison: shocks, outliers and uncertainty

- [OBS] Dropping pandemic observations is acceptable for estimating VAR parameters
  but understates forecast uncertainty; the ECB paper scales the shock variance
  instead (https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp2461~fe732949ee.en.pdf). Stochastic volatility augmented with outlier
  states, combining transitory and persistent volatility changes, makes pandemic
  density forecasts much less sensitive to outliers
  (https://www.clevelandfed.org/-/media/project/clevelandfedtenant/clevelandfedsite/publications/working-papers/2021/wp2102r.pdf). In a Bayesian
  dynamic factor model, stochastic volatility improves density and tail forecasts in
  some periods but not point forecasts consistently
  (https://www.federalreserve.gov/econres/feds/bells-and-whistles-of-nowcasting-models-which-matter-and-when.htm). For US data, giving more weight to models
  that allow for the volatility shifts of the Great Moderation substantially improves
  density accuracy, although neither approach studied there gives accurate real-time
  forecast densities for recent data
  (https://www.norges-bank.no/globalassets/upload/english/publications/working-papers/2008/norges_bank_working_paper_2008_01.pdf).
- [INTERP] Verdict: for our interval coverage target, handling volatility
  shifts is a lever on both sides of the comparison, so every core model gets it. The
  papers do not measure its size against the choice between standard and frontier
  models, so our backtest has to.

## Comparison: combining models

- [OBS] Equal weights are often hard to beat, partly because tests comparing
  combination schemes have low power and favour the naive approach
  (https://arxiv.org/pdf/2308.05263); the combination review reports Blanc and Setzer's explanation of why equal
  weights are often a good choice in practice
  (https://arxiv.org/pdf/2205.04216). A committee method built on
  ridge regression with shrinkage toward equal weights beat equal weights in the
  pandemic recession on survey data (https://arxiv.org/pdf/2109.13801). In
  the world trade paper an equal-weight pool did not improve accuracy
  (https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp2836~6b34f0492c.en.pdf).
- [INTERP] Verdict: keep equal weights as the default, and test one shrink-to-equal
  scheme against it, not a fully optimised one.

## Overall verdict: industry standard against frontier

- [INTERP] Neither group wins everywhere. The frontier has credible, trade-specific
  wins in the first quarters, provided the method keeps a linear or factor core. The
  standard toolkit wins one to three years out and in specifying trade demand, which
  is where most of our horizon lies. The largest improvement over our current
  univariate ensemble should come from adding information the ensemble does not see
  (monthly indicators early on; foreign demand, relative prices and import-weighted
  domestic demand later), from handling volatility shifts, and from combining a few
  diverse models, not from any single new algorithm. No source supports a fixed
  multiple of improvement, so the target must be measured in our own backtest.

## Recommendation: which models to run

- [INTERP] Short layer, the current and next quarters: (a) a
  mixed-frequency dynamic factor model on Finnish customs trade, prices, partner
  activity and surveys, the standard benchmark; (b) a pool of small bridge equations,
  for transparency; (c) the three-step chain of pre-selection, factor extraction and
  a Macroeconomic Random Forest, the frontier chain with trade-specific evidence;
  linear gradient boosting and mixed linear and tree boosting are variants to test in
  the same chain, not yet shown to beat the factor model on trade.
- [INTERP] Medium layer, the rest of the horizon: (d) a quarterly Bayesian
  VAR with shrinkage priors and pandemic volatility scaling, in log levels or growth
  rates as our backtest decides, jointly
  for Finnish trade volumes and prices, foreign demand, the real exchange rate and
  activity; (e) error-correction export and import equations using partner-import
  foreign demand, import-intensity-adjusted domestic demand and relative prices, with
  drivers from the VAR or from published projections.
- [INTERP] Challengers, registered and scored but not in the combination until they
  beat the core: an LSTM on the same monthly panel, and a time-series foundation model
  used as a hybrid on the residuals of model (d), following the evidence that their
  errors are nearly orthogonal to econometric ones.
- [INTERP] Combination and scoring: equal weights per horizon over the core models
  that pass their pre-registered tests, one shrink-to-equal alternative, and the
  current univariate ensemble kept as the benchmark, all scored on point accuracy and
  interval coverage in the same backtest.
- [INTERP] Not recommended: plain random forests or gradient boosting on our short
  quarterly sample, chat-style language models as forecasters, and building a DSGE or
  agent-based model, because the evidence above is weak for our setting or the cost is
  out of proportion. The model mathematics, data mapping and the decisions for Tatu
  are in `docs/design/trade-models-v2.md`; nothing is registered or coded until he
  approves.

## Data gaps

- [INTERP] Not read, because the approved-sites workflow could not download them:
  the International Monetary Fund and Bank of Finland sites answered the download
  workflow with HTTP errors (access refused or method not allowed), the National Bureau of Economic Research site
  was down when the papers were requested, downloads from the Kansas City and
  St. Louis Fed sites failed with connection errors, and one Cleveland Fed address returned "not found".
  The failures are recorded per paper in the screening log. None of their findings are used here; they are listed with
  code `E7` in the screening log. This is a flagged gap: Tatu decided
  to leave it documented rather than add papers by hand, so the review may
  miss International Monetary Fund and Bank of Finland work on trade forecasting.
- [INTERP] Quarterly Finnish domestic demand components, needed for
  import-intensity-adjusted demand, are not pinned in data/series.toml yet; the
  input-output tables that give import contents are pinned, but only as annual tables. Only one data vintage is pinned, so the backtest can mimic
  publication lags but is not a true real-time test.

## Sources

- See the URLs above; quotes are in `notes/evidence/trade-forecasting-literature.md`.
