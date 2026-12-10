# Trade forecasting models, version 2: proposal for approval

Status: **proposal, not approved.** Nothing here is registered, coded or run until Tatu
approves it. It replaces the first indicator proposal (direct ADL regressions per
horizon), which was not based on a literature search.

The literature behind each choice is in
`notes/2026-12-10-trade-model-literature-review.md`, with verbatim quotes in
`notes/evidence/trade-forecasting-literature.md`. This document only states the
mathematics, the assumptions and the data mapping. It contains no forecast figures.

## 1. The problem

Targets (confirmed by Tatu 2026-12-10, `forecasting/targets.toml`): Finland's quarterly
national accounts exports and imports of goods and services, volume and value,
seasonally and working-day adjusted. Horizon: from the first unpublished quarter to Q4
of year + 3, so up to 13 quarters ahead.

Notation, for one target:

- `y_t`: log of the target in quarter `t`; `Δy_t = y_t − y_{t−1}`.
- `x_{i,m}`: monthly indicator `i` in month `m` (transformed to log or log difference).
- `x^Q_{i,t}`: its quarterly aggregate (mean of the three months of quarter `t`).
- `h`: horizon in quarters from the last published quarter `T`.
- Forecast information set `Ω`: every monthly observation published by the forecast
  date, so the latest quarter may be partly observed (the "ragged edge").

Two facts from the literature shape the design. Indicator models are built for the
current and next quarter, and models that must forecast their own drivers lose
accuracy quickly with the horizon. Hence two layers, combined per horizon.

## 2. Layer A: short horizon (h = 0, 1, 2)

### A1. Combination of small bridge equations

As in the ECB toolbox (Bańbura et al. combination). For every set `S` of one or two
monthly indicators from the pool `P` (section 5):

```
Δy_t = β0 + α Δy_{t−1} + Σ_{i∈S} Σ_{l=0..q} β_{i,l} x^Q_{i,t−l} + ε_t ,   ε_t ~ N(0, σ_S²)
```

- `q ∈ {0, 1}`, fixed before testing (proposal: `q = 1`).
- Missing months of `x_i` in the current and next quarters are filled by an auxiliary
  model. The toolbox uses a BVAR with six lags; proposal: the same, with the BVAR of
  section 3 written at monthly frequency on the pool `P`.
- `h > 0`: iterate the equation, feeding `Δŷ` back and the filled `x̂`.
- Point forecast: equal-weight mean over all `|P| + |P|(|P|−1)/2` equations.
- Density: linear pool of the equations' Gaussian predictive densities (each with
  variance `σ̂_S²` plus the auxiliary model's indicator uncertainty, by simulation).

Assumptions: linear, constant coefficients; indicators' monthly dynamics are captured
by the auxiliary BVAR; equal weights (no estimated weights).

### A2. Mixed-frequency dynamic factor model

Bańbura and Modugno form, as used in the toolbox; implementation
`statsmodels.tsa.statespace.dynamic_factor_mq.DynamicFactorMQ` (EM algorithm, Kalman
smoother; checked to import in this environment).

```
Monthly state:     X_m = Λ F_m + e_m
Factors:           F_m = A1 F_{m−1} + … + Ap F_{m−p} + u_m ,   u_m ~ N(0, Q)
Idiosyncratic:     e_{i,m} = φ_i e_{i,m−1} + v_{i,m}
Quarterly target (Mariano–Murasawa): Δy_t ∝ 1·Δy*_m + 2·Δy*_{m−1} + 3·Δy*_{m−2}
                                       + 2·Δy*_{m−3} + 1·Δy*_{m−4}
```

where `y*_m` is the latent monthly value of the target and the quarterly growth is
observed in the third month of each quarter. The weights 1, 2, 3, 2, 1 are the ones
hard-coded in the statsmodels implementation (`multipliers = [1, 2, 3, 2, 1]` in
`dynamic_factor_mq.py`, checked in statsmodels 0.15.0).

- Blocks: a global block (CPB world trade, euro-area imports, partner industrial
  production) and a Finland block (customs trade, Finnish industrial production,
  trade prices). Proposal: one factor per block, `p = 2`; both fixed before testing.
- Missing data and ragged edge are handled by the Kalman filter.
- Density: Gaussian, from the state-space forecast variance.

Assumptions: a few common factors drive all series; Gaussian shocks; constant
loadings; idiosyncratic terms AR(1) and mutually uncorrelated.

### A3. Challenger: three-step machine learning

The ECB world-trade chain: (1) least angle regression pre-selects `k` indicators from
the full pool; (2) principal components extract `r` factors `G_t` from them; (3) the
Macroeconomic Random Forest regresses the target on the factors and own lags:

```
Δy_t = X_t' β_t + ε_t ,  X_t = (1, Δy_{t−1}, G_t) ,  β_t = forest(S_t)
```

where `S_t` is a set of state variables (lags of `X_t` and a time trend) and each
tree splits the sample on `S_t`, fitting a ridge-penalised linear regression in each
leaf; `β_t` is the average over trees ("generalized time-varying parameters").

- Proposal: `k`, `r` and the forest settings chosen by time-series cross-validation
  inside each training window only (never on the test period).
- Package: `MacroRandomForest` on PyPI (to be installed and checked; not done yet).
- Role: challenger with its own pre-registered hypothesis; enters the combination only
  if it passes.

Assumptions: few informative indicators; coefficients may vary with the state; the
short quarterly sample is the main risk (the ECB paper reports tree-based methods
struggling with small samples).

## 3. Layer B: medium horizon (h = 1 … 13)

### B1. Quarterly Bayesian VAR in log levels

```
z_t = c + A1 z_{t−1} + … + Ap z_{t−p} + s_t ε_t ,   ε_t ~ N(0, Σ)
```

- `z_t` (proposal): log export volume, log import volume, log export price, log import
  price (the value targets are volume + price), foreign demand `f_t` (section 5), real
  effective exchange rate `q_t`, Finnish industrial production, world trade volume.
  Monthly series enter as quarterly averages. `p = 4`.
- Priors: Normal–inverse-Wishart; Minnesota prior on `A1…Ap` (own first lag centred
  on one, others on zero), plus sum-of-coefficients and single-unit-root priors; flat
  prior on `c`. Prior tightness `λ` (and the two extra prior weights) chosen by
  maximising the marginal likelihood, which is closed-form for this conjugate setup.
- Pandemic (ECB VAR paper): `s_t = 1` before the first pandemic quarter `t*`;
  `s_{t*} = s̄0`, `s_{t*+1} = s̄1`, `s_{t*+2} = s̄2`, and `s_{t*+j} = 1 + (s̄2 − 1) ρ^{j−2}`
  afterwards. `θ = (s̄0, s̄1, s̄2, ρ)` is estimated with the prior hyperparameters by
  marginal likelihood (dividing row `t` of the system by `s_t` gives a standard
  conjugate BVAR).
- Forecasts: draws from the posterior predictive distribution (parameter uncertainty
  included, unlike the current univariate models); points are medians, intervals are
  quantiles of the draws. Annual growth computed from each draw.
- Later upgrade, not in this proposal: outlier-augmented stochastic volatility
  (Cleveland Fed paper).

Assumptions: linear dynamics in levels (cointegration left to the priors); constant
coefficients; the pandemic only changed shock variance, not the dynamics.

### B2. Structural error-correction equations

Imperfect-substitutes export equation, single-equation error correction form:

```
Δx_t = c + γ [x_{t−1} − β1 − β2 f_{t−1} − β3 q_{t−1}]
       + Σ_{i=1..k} δ_i Δx_{t−i} + Σ_{i=0..k} θ_i Δf_{t−i} + Σ_{i=0..k} φ_i Δq_{t−i} + ε_t
```

`x` = log export volume, `f` = log foreign demand, `q` = log real effective exchange
rate (defined so that a rise is a gain in competitiveness). Expected signs: `γ < 0`,
`β2 > 0` (unity if market share is stable), `β3 > 0`. Proposal: `k = 1`, `β2` free.

Import equation, same form, with `m` = log import volume, `d` = log domestic demand
and `p_m − p_d` = log relative import price:

```
Δm_t = c + γ [m_{t−1} − β1 − β2 d_{t−1} − β3 (p_m − p_d)_{t−1}] + dynamics + ε_t
```

Import-intensity-adjusted demand (weighting demand components by their import content
from the input-output tables) is the standard refinement, but its source paper could
not be downloaded, so it is not proposed yet. Quarterly domestic demand is not pinned
yet (see decisions).

Drivers `f, q, d, p` for future quarters come from either:

1. **Unconditional:** the B1 posterior draws, so the equations add structure, not new
   information; or
2. **Conditional (scenario):** published projections of foreign demand and exchange
   rates (for example the European Commission's, whose site is approved), reported
   separately and labelled as conditional on those assumptions.

Assumptions: long-run demand and price elasticities are constant; foreign demand and
competitiveness are weakly exogenous for Finnish exports.

## 4. Combination and benchmarks

- Benchmark: the current univariate ensemble (ARIMA, AR, ETS), unchanged.
- Per horizon, equal weights over the models that passed their pre-registered test:
  layer A models for `h ≤ 2`, layer B models for all `h`. No estimated weights.
- Density: linear pool, `p(y) = (1/K) Σ_k p_k(y)`; intervals are its quantiles.

## 5. Data mapping (all pinned series, read with `datalayer.load`)

| Role | Series ID | Transform |
|---|---|---|
| Targets | `FI_QNA_EXP_Q`, `FI_QNA_IMP_Q` | log level, SA+WDA |
| Customs trade values, monthly | `FI_TULLI_SITC1_HIST_M`, `FI_TULLI_SITC1_M` | log, seasonally adjusted by `features/seasonal.py` |
| Customs volume proxy | customs value divided by export or import price index (`FI_PRICE_EXPIMP_M`) | log |
| Trade prices | `FI_PRICE_EXPIMP_M` | log |
| World trade, euro-area imports | `WORLD_CPB_WTM_M` | log volume |
| Partner industrial production | `DEU/SWE/USA/NLD/CHN/NOR/POL/GBR_UNIDO_IIP_SA_M` | log |
| Foreign demand `f_t` | partner IP weighted by `BIS_EER_WEIGHTS_BROAD`, or CPB euro-area imports | log |
| Real effective exchange rate `q_t` | `FI_BIS_EER_M` (real, broad) | minus log |
| Finnish industrial production | `FIN_UNIDO_IIP_SA_M` | log |
| Domestic demand `d_t` | not pinned | — |

Customs volume indices exist only for recent years, so they are not used for
estimation.

## 6. Evaluation

- Same expanding-window backtest as the first forecast round (same origins, horizons,
  MASE, 80 % coverage, DM test with HLN correction, Holm correction across the
  pre-registered hypotheses).
- Ragged edge: at each origin, monthly series are cut at the release lag observed in
  the pinned vintage (measured from the data, recorded per series). Only one vintage
  is pinned, so revisions are not reproduced; this is stated in every result.
- Proposed hypotheses (each registered before testing, two PRs per hypothesis):
  - H1: the layer A combination beats the univariate ensemble at `h = 1`.
  - H2: the BVAR beats the univariate ensemble at `h = 4` and `h = 8`.
  - H3: the horizon-wise combination beats each of its members at `h = 1, 4, 8`.
  - H4 (challenger): the three-step ML model beats the bridge combination at `h = 1`.

## 7. Decisions for Tatu

1. Approve the two-layer model set (A1, A2, B1, B2) with the univariate ensemble as
   the benchmark.
2. Run the machine-learning challenger (A3) now, or after the core models.
3. Foreign demand: partner industrial production with BIS trade weights, or CPB
   euro-area import volumes, or both as separate VAR variables.
4. Structural equations: unconditional (drivers from the BVAR), conditional on
   European Commission projections, or both.
5. Register quarterly domestic demand (Statistics Finland API) for the import equation.
6. Foundation models: deferred (univariate, post-shock bias, model downloads from
   unapproved sites).
7. Sites to approve so the missing papers can be read: `oecd.org`,
   `bankofengland.co.uk`; and a fix for the Bank of Finland and IMF sites, which refuse
   GitHub's servers.
