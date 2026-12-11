# Literature review protocol: models for forecasting Finland's foreign trade

Status: protocol fixed on 2026-12-10, before screening. Changes after this date are
listed at the end with the reason.

## Question

Which models are used, and which perform best out of sample, for forecasting a
country's exports and imports (volumes, values, prices) at horizons from the current
quarter to about three years ahead; and which recent methods (machine learning,
foundation models, density forecasting) improve on them?

## Where we search

Only sites approved in `pohjanlaakso/research-sources` (`sources/sites.toml`), because
every included paper must be downloaded and quoted from there:
arXiv, NBER, ECB, European Commission, IMF, Bundesbank, Norges Bank, Bank of Finland,
WTO, Nature, the Federal Reserve Board and the twelve Reserve Banks.

Search engine: the session's web search, restricted to those sites with its domain
filter. Each query is run once per site group:

- G1 central banks: ecb.europa.eu, bundesbank.de, norges-bank.no, bof.fi,
  federalreserve.gov and the Reserve Bank sites
- G2 international bodies: imf.org, wto.org, ec.europa.eu, commission.europa.eu
- G3 working-paper and preprint servers, journals: nber.org, arxiv.org, nature.com

## Queries

| ID | Query |
|---|---|
| Q01 | forecasting exports imports econometric model out-of-sample |
| Q02 | nowcasting world trade |
| Q03 | export demand equation foreign demand real exchange rate forecasting |
| Q04 | import demand elasticity import intensity demand components |
| Q05 | trade volumes error correction model forecasting |
| Q06 | MIDAS mixed frequency forecasting |
| Q07 | bridge equations nowcasting GDP monthly indicators |
| Q08 | dynamic factor model nowcasting |
| Q09 | Bayesian VAR forecasting large |
| Q10 | small open economy forecasting model evaluation |
| Q11 | machine learning macroeconomic forecasting |
| Q12 | random forest boosting neural network forecasting macroeconomic |
| Q13 | foundation model transformer time series forecasting economic |
| Q14 | forecast combination equal weights |
| Q15 | density forecast evaluation calibration |
| Q16 | COVID outliers forecasting VAR |
| Q17 | great trade collapse trade elasticity forecasting |
| Q18 | foreign demand projections methodology |
| Q19 | Finland forecasting model exports |
| Q20 | global value chains trade forecasting |

## Inclusion rules

A paper is included if all hold:

1. It is on an approved site as a full text (PDF or HTML).
2. It does one of: (a) forecasts or nowcasts trade (exports, imports, world trade,
   trade prices) with an out-of-sample evaluation; (b) forecasts a macro aggregate
   (GDP, industrial production, inflation) with a model class we could use for trade,
   with an out-of-sample evaluation against benchmarks; (c) reviews or surveys
   forecasting methods; (d) sets out a method we would need (pandemic outliers,
   forecast combination, density evaluation, trade-demand specification).
3. It is in English.

## Exclusion rules

- No out-of-sample forecast evaluation and not a survey or method paper (for example
  purely structural or policy-simulation studies).
- Firm-level or product-level trade studies whose method does not aggregate to a
  national forecast.
- Financial-market forecasting only (asset prices, volatility).
- Duplicates: the same paper on two sites counts once (the first approved copy).
- Slides, blog posts and non-technical summaries, when the full paper is available.

## Records

- `docs/literature/screening.csv`: one row per unique paper found, with the query and
  site group that found it, the decision (`include` / `exclude`) and the reason code.
- Reason codes: `E1` no out-of-sample evaluation, `E2` firm/product level, `E3`
  financial only, `E4` duplicate, `E5` not full text / summary only, `E6` off topic,
  `E7` full text could not be downloaded by the approved-sites workflow.
- Each included paper is tagged `standard` (model classes in routine use at central
  banks and international bodies: bridge equations, MIDAS, dynamic factor models,
  BVARs, error-correction trade equations, semi-structural and DSGE projection models,
  equal-weight combinations) or `frontier` (machine learning, neural networks,
  foundation models, nonparametric or time-varying extensions, new data such as
  satellite or ship-tracking). A paper that compares models from both groups head to
  head is tagged `both`. The review compares the two groups on the same
  questions and ends with a recommendation of which models to run.
- For each included paper the extraction columns are filled from the downloaded text:
  model class, target, country, frequency, horizon, benchmark, main finding (with the
  quote saved in `notes/evidence/`).
- Download failures are recorded, not replaced by another copy from an unapproved site.

## Changes after fixing the protocol

- 2026-12-10: G2 and G3 were searched together, one search per query over the seven
  G2 and G3 sites, instead of one search per group (Q01 and Q02 were run per group
  before this change). G1 stayed one search per query.
- 2026-12-10: screening runs in two stages. Stage 1 screens title and search snippet;
  papers that pass or are unclear (`FT`) are downloaded. Stage 2 decides on the full
  text. Both stages are recorded in `screening.csv`.
- 2026-12-10: reason code `E7` and the `standard` / `frontier` tag added (above),
  following Tatu's instruction that the review compare industry-standard models with
  state-of-the-art ones and end in a recommendation.
- 2026-12-10: tag `both` added for head-to-head comparisons of the two groups.
- 2026-12-10: Tatu decided that the `E7` gap (IMF and Bank of Finland papers refused
  to the download workflow) is flagged in the review, and that no papers are added by hand.
- 2026-12-11: Tatu asked for another attempt at the `E7` papers. He approved two more
  sites in the sources repository: the Internet Archive (Wayback Machine) and EconStor
  (ZBW). Each `E7` paper was requested as the archived copy of its original address
  (`https://web.archive.org/web/<timestamp>id_/<original url>`); for the BOFIT paper the
  EconStor copy was used. Of the 52 `E7` papers, 42 were recovered and screened on
  full text with the same rules (recorded in `screening.csv`: the `note` column gives
  the copy's address); 34 were included and 8 excluded. 10 remain `E7` because
  no readable archived or mirrored copy was found (six short Bank of Finland "Articles on the
  Economy", the IMF Finland Article IV report, a chapter of the IMF financial
  programming book and two recent IMF working papers). The included count is now 160
  (101 `standard`, 50 `frontier`, 9 `both`). Ng's paper on modelling after COVID-19
  was also downloaded from arXiv; it is the same paper as the recovered NBER copy,
  which is the one screened.
