# Trade forecasting models, version 5: approved design, frontier against standard

Status: version 4 **approved by Tatu on 2026-12-11** (section 7), with frontier and
standard models competing at every horizon. Version 5 adds the answers Tatu gave on
2026-12-11 to the open questions (section 8: tails, combinations, threshold
error correction, no-leakage rules); section 8 is **awaiting Tatu's OK**. Nothing is registered, coded or run until this document is
merged. It replaces the first indicator proposal (direct ADL regressions per
horizon), which was not based on a literature search.

The literature behind each choice is in
`notes/2026-12-10-trade-model-literature-review.md` (a protocol-based review of 160
papers, comparing industry-standard models with state-of-the-art ones; protocol and
screening log in `docs/literature/`), with verbatim quotes in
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

Three findings from the review shape the design. (1) In the first quarters,
two state-of-the-art methods have trade-specific evidence of beating the standard
dynamic factor model: the Macroeconomic Random Forest after pre-selection and factor
extraction, and LSTMs. Linear and mixed boosting are variants still to be shown on trade. (2) One to
three years out, the standard toolkit (shrinkage VARs, trade equations on
foreign demand and relative prices) is better supported, and simple benchmarks stay
hard to beat. (3) Handling volatility shifts and combining a few diverse models
matter as much as the choice of algorithm.

Version 4 follows Tatu's decision of 2026-12-11: the frontier methods compete head to
head against the standard models at every horizon, instead of being assigned to a
layer in advance. The literature's horizon split (frontier strongest early, standard
stronger later) becomes a set of pre-registered hypotheses that our backtest tests,
not a design assumption. Sections 2 and 3 still group the models by where the
literature expects them to be strongest, but every model in the competition
produces forecasts for every horizon `h = 0 … 13` (section 4).

## 2. Models built for the first quarters (all forecast every horizon)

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

### A3. Three-step machine learning (frontier)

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
- Role: lead frontier competitor (it is the frontier method with trade-specific
  evidence against a dynamic factor model). Like every model it enters the
  combination only if it passes its pre-registered test. Variant to test alongside:
  linear-plus-tree boosting (LGB+) in step 3.

Assumptions: few informative indicators; coefficients may vary with the state; the
short quarterly sample is the main risk (the ECB paper reports tree-based methods
struggling with small samples).

## 3. Models built for one to three years ahead (all forecast every horizon)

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
coefficients; the pandemic only changed shock variance, not the dynamics. Levels
are our starting choice, not a literature finding: the Chicago Fed paper only shows
that levels versus growth rates strongly affects accuracy, so a growth-rate variant
is run in the same backtest and the better one is kept.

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

Proposed demand measure for imports: import-intensity-adjusted demand,
`d_t = log Σ_c w_{c,t} D_{c,t}`, where `D_c` are the demand components (private
consumption, government consumption, investment, exports) in volume and `w_{c,t}` their
import contents from the input-output tables, normalised to sum to one (the WTO paper
reports it predicts import changes better than GDP). Needs quarterly demand
components (not pinned yet) and import contents; the input-output tables are pinned
but annual, so the weights would be interpolated or held constant within a year (see decisions).
Fallback if not approved: total final demand.

Drivers `f, q, d, p` for future quarters come from either:

1. **Unconditional:** the B1 posterior draws, so the equations add structure, not new
   information; or
2. **Conditional (scenario):** published projections of foreign demand and exchange
   rates (for example the European Commission's, whose site is approved), reported
   separately and labelled as conditional on those assumptions.

Assumptions: long-run demand and price elasticities are constant; foreign demand and
competitiveness are weakly exogenous for Finnish exports.

### More frontier competitors

- **C1. LSTM on the monthly panel**: one network per target, inputs the same
  indicators as A2, unrestricted-MIDAS input layout, early stopping on a validation
  block inside each training window. Evidence: beat dynamic factor models for global
  export values and volumes; risk: overfitting on short samples.
- **C2. Foundation-model hybrid**: a pre-trained time-series foundation model
  forecasts the residuals of B1, and the hybrid forecast is B1 plus that residual
  forecast. Evidence: foundation-model and econometric errors nearly orthogonal at
  short horizons; zero-shot use alone shows bias after shocks. C2 is a slot: each
  candidate model fills it as its own competitor (C2a, C2b, ...), all scored against
  B1. Candidates (Tatu, 2026-12-11): Mistral's Timestral, through Mistral's API, and
  open-weight models from Hugging Face. The C2 candidates are listed at registration,
  before any result. Only public statistics are sent to the API. Before C2 can run:
  an API key stored as a repository secret, the API and Hugging Face hosts allowed
  for the workflow that runs the backtest, and the exact model versions pinned, so
  that results can be reproduced.
- **C3. Error-correction equations plus machine learning on their errors** (Tatu,
  2026-12-11): B2 is estimated as specified; at each origin, gradient boosting is
  trained on B2's out-of-sample errors from earlier origins only, with the same
  regressors as B2 (foreign demand, relative prices, import-intensity-adjusted demand)
  and B2's previous error as inputs. The C3 forecast is B2's forecast plus the
  predicted error. It tests whether the nonlinearity, such as larger responses in
  large shocks, can be learned on top of the econometric equations. Evidence: the
  same near-orthogonality of econometric and machine-learning errors as for C2; no
  source in the review shows this in production use, where the judgemental
  counterpart is add-factors on model residuals.

## 4. The competition, combination and benchmarks

| Side | Models |
|---|---|
| Standard | A1 bridge pool, A2 mixed-frequency DFM, B1 Bayesian VAR, B2 error-correction equations |
| Frontier | A3 three-step ML (MRF; LGB+ variant), C1 LSTM, C2 foundation-model hybrid, C3 error-correction plus ML on errors |
| Benchmark | the current univariate ensemble (ARIMA, AR, ETS), unchanged |

- Every model forecasts every horizon `h = 0 … 13` from the same origins and data
  cut-offs. Models built for the first quarters reach later horizons by direct
  forecasting (one fitted equation or network per horizon); the bridge pool's
  indicators beyond the data are extended with their own AR forecasts; the BVAR and
  the error-correction equations iterate.
- Each model is scored per horizon against the benchmark and against its rival on
  the other side (section 6), and the two sides are scored as blocks: the
  equal-weight combination of the standard side against that of the frontier side.
- The final forecast, per horizon, is the equal-weight combination of every model,
  from either side, that beat the benchmark on its pre-registered test at that
  horizon. So the competition, not the literature, decides which side carries each
  horizon.
- One alternative scheme, tested against equal weights: weights from a ridge
  regression of outcomes on member forecasts shrunk towards equal weights
  (`w = argmin Σ (y − F w)² + λ ‖w − 1/K‖²`, `λ` by rolling cross-validation). The
  review finds that optimised weights rarely beat equal ones, so only this
  shrink-to-equal form is proposed.
- Density: linear pool, `p(y) = (1/K) Σ_k p_k(y)`; intervals are its quantiles. Each
  member keeps its own volatility handling (B1: pandemic variance scaling).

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
| Domestic demand `d_t`, domestic deflator | `FI_QNA_DEMAND_Q` (pinned in PR 26) | log, import-intensity weighted (section 3) |

Customs volume indices exist only for recent years, so they are not used for
estimation.

## 6. Evaluation

- Same expanding-window backtest as the first forecast round (same origins, horizons,
  MASE, 80 % coverage, DM test with HLN correction, Holm correction across the
  pre-registered hypotheses). Tatu, 2026-12-11: plain DM for now; Clark–West, the
  Model Confidence Set and separate coverage tests are parked for later.
- Error decomposition (Tatu, 2026-12-11), reported for every model and horizon next
  to the headline scores, as diagnostics that do not decide the combination:
  squared error split into bias squared (mean error, with a test of zero mean) and
  error variance; the variance split further by a Mincer–Zarnowitz regression of
  outcomes on forecasts (slope below one = forecasts too volatile, above one = too
  timid) and the remaining unpredictable part. The learning-theory "variance" (how
  much a model's forecast moves when it is re-estimated on a different sample) is
  measured as the spread of each model's forecasts for the same target quarter
  across the expanding and rolling windows and across adjacent origins.
- Robustness (Tatu, 2026-12-11, option 2 of the window question): every hypothesis is
  also scored on a rolling-window backtest with the same origins, re-estimating each
  model on the last 40 quarters only (proposed length, fixed at registration before
  any result is seen). The expanding window stays the headline; the rolling result is
  reported next to it and does not change which models enter the combination. It
  shows whether a model wins because it adapts to breaks.
- Ragged edge: at each origin, monthly series are cut at the release lag observed in
  the pinned vintage (measured from the data, recorded per series). Only one vintage
  is pinned, so revisions are not reproduced; this is stated in every result.
- Proposed hypotheses (each registered before testing, two PRs per hypothesis):
  - Horizon groups for the head-to-head tests: nowcast `h = 0, 1`, short
    `h = 2 … 4`, medium `h = 5 … 13`; each test is run in each group.
  - H1 (sides): the frontier combination beats the standard combination.
  - H2 (pairs, frontier against standard): A3 against A2; C1 against A2; C2 against B1;
    A3 against B1; C3 against B2.
  - H3: each side's combination beats the univariate ensemble.
  - H4: the final combination (section 4) beats the univariate ensemble and each of
    its members.
  - H5: the shrink-to-equal combination beats equal weights.
  - What the literature predicts, recorded before testing: the frontier side wins the
    nowcast group and the standard side wins the medium group. If the backtest says
    otherwise, the backtest wins.
- Improvement target: the review gives no basis for a fixed multiple. Proposed
  measurable target, to be confirmed: the final combination's MASE relative to the
  univariate ensemble, reported per horizon with its DM test, and 80 % interval
  coverage within the test's tolerance.

## 7. Decisions (Tatu, 2026-12-11)

Tatu approved the design on 2026-12-11 with one change, now in sections 1, 4 and 6:
the frontier methods compete head to head against the standard models at every
horizon. His words: "I want the models to compete against each other: the frontier
methods against the standard models otherwise all is good." Where a decision offered
options, the reading taken here (to be corrected if wrong):

1. Model set: approved, both sides as listed in section 4.
2. Frontier competitors C1 and C2: approved as full competitors. C2 candidates
   (Tatu, 2026-12-11): Timestral via Mistral's API and open-weight models from
   Hugging Face; access set up as in section 3 before C2 runs.
3. Foreign demand: both measures, as separate VAR variables, each tested.
4. Structural equations: both unconditional (drivers from the BVAR) and conditional on
   European Commission projections.
5. Import demand: register quarterly demand components from the Statistics Finland
   API and derive import contents from the pinned annual input-output tables.
6. Missing papers: Tatu asked on 2026-12-11 for another attempt at the IMF, Bank of
   Finland and NBER papers through other routes; any new site goes through a sources PR.
7. Improvement target: MASE ratio to the univariate ensemble and 80 % coverage, per
   horizon, as in section 6.

## 8. Version 5 additions (Tatu's answers of 2026-12-11; awaiting his OK)

Tatu's answers: (1) heavy tails only as one alternative, flagged as a built-in
assumption, and a question about jump-diffusion processes; (2) yes to trimmed-mean
and median combinations; (3) yes to a threshold error-correction model; (4) the
40-quarter rolling window is OK, and no normalisation, standardisation, averaging or
scaling may use data from outside the estimation window.

### 8.1 Tails: Gaussian stays the baseline; Student-t is one flagged variant

The peso problem: the sample has only a few large trade collapses, so the shape of the
tails cannot be learned reliably from it. Every tail model below therefore states an
assumption that the data can barely test. The baseline of every model stays Gaussian.

**Variant B1-t (built-in assumption: Student-t shocks).** In B1,

```
ε_t = √ω_t η_t ,   η_t ~ N(0, Σ) ,   ω_t ~ InvGamma(ν/2, ν/2)
```

so `ε_t` is multivariate Student-t with `ν` degrees of freedom. `ν` is estimated with
the other parameters inside each estimation window (Gibbs sampler, since the
conjugate closed form is lost), with a prior that puts most weight on moderate tails
(prior to be stated at registration). It replaces nothing: B1 (Gaussian) and B1-t run
side by side, and every result of B1-t carries the label "assumes Student-t shocks".
Because heavier tails mostly widen intervals and move point forecasts little, B1-t is
compared with B1 on 80 % coverage (reported) as well as on the DM test of points.

The earlier draft of the maths page said "tail calibration on the longest pinned
history". That would leak future data into early origins and is withdrawn: `ν` is
estimated inside each window only.

**Jump-diffusion (explained as an option, not added).** A jump-diffusion adds rare,
discrete jumps to the ordinary Gaussian shocks. In quarterly discrete time, for a
growth rate,

```
Δy_t = μ + σ u_t + Σ_{j=1..N_t} J_j ,   u_t ~ N(0, 1) ,
N_t ~ Poisson(λ) ,   J_j ~ N(μ_J, σ_J²)
```

So each quarter is ordinary with probability `e^{−λ}` and contains one or more jumps
otherwise. The shock is a mixture of normals: unlike Student-t, it can be skewed
(`μ_J < 0` makes collapses more likely than booms), and it separates "normal noise"
from "rare break". The costs, on our data:

- Identification: `λ`, `μ_J` and `σ_J` are estimated from the handful of jump quarters
  in the sample. That is the peso problem in its sharpest form; the estimates would be
  driven mainly by the prior.
- Point forecasts: with `μ_J ≠ 0` the expected jump `λ μ_J` shifts every point forecast
  each quarter, a built-in drift that would have to be flagged like the t assumption.
- Literature: the 160-paper review has no paper that forecasts trade with jumps in
  levels. What it has is the macro version of the idea, outliers as random jumps in
  volatility: the Cleveland Fed paper's outlier-augmented stochastic volatility,
  already listed as a later upgrade of B1 (section 3), which models "extreme
  observations as random shifts in the stochastic volatility"
  (`notes/evidence/trade-forecasting-literature.md`).

Tatu chose on 2026-12-11 (of: leave jumps out; add B1-OSV; also add a
jump-diffusion variant of B2): **add B1-OSV**, the reviewed literature's form of
jumps. Jump-diffusion in levels is not added.

**Variant B1-OSV (built-in assumption: outliers are jumps in volatility).** B1 with
outlier-augmented stochastic volatility, after the Cleveland Fed paper:

```
ε_t = A⁻¹ Λ_t^{1/2} O_t η_t ,   η_t ~ N(0, I)
log λ_{i,t} = log λ_{i,t−1} + v_{i,t}         (persistent volatility, random walk)
o_{i,t} = 1 with probability 1 − p_i, otherwise a draw above one   (transitory outlier)
```

`A` is lower triangular with ones on the diagonal, `Λ_t = diag(λ_{1,t}, …)`,
`O_t = diag(o_{1,t}, …)`. A one-off jump in a quarter is an outlier `o_{i,t} > 1`
that does not raise future volatility; a lasting change goes into `λ_{i,t}`. The
outlier probability `p_i` and the outlier-size distribution have priors; their exact
settings are taken from the paper's text and quoted in `notes/evidence/` at
registration, not from memory. Estimated by MCMC inside each window. B1-OSV replaces
the pandemic scaling `s_t` (it handles the pandemic as outliers), runs beside B1 and
B1-t, and every result carries the label "assumes outlier-augmented stochastic
volatility". Like B1-t, it is compared with B1 on 80 % coverage as well as on points.

### 8.2 Trimmed-mean and median combinations

For horizon `h`, with `K_h` the members of the final combination (section 4) and
their forecasts sorted `ŷ_(1) ≤ … ≤ ŷ_(K)`:

```
trimmed mean:  ŷ^TM = (1/(K − 2)) Σ_{k=2..K−1} ŷ_(k)          (needs K ≥ 4)
median:        ŷ^MED = median(ŷ_(1), …, ŷ_(K))
```

One member is trimmed from each end; with fewer than four members the trimmed mean
falls back to the median and this is reported. Intervals: the same rule applied to the
members' quantiles, quantile by quantile. The earlier idea of dropping the
consistently worst member is not added. Hypotheses: H5b trimmed mean beats equal
weights, H5c median beats equal weights (same test and Holm family as H5).

### 8.3 Threshold error-correction model (B3, standard)

B3 is B2 with two regimes for the short-run dynamics and the speed of adjustment,
and one long-run relation shared by both regimes:

```
Δx_t = Σ_{r=1,2} 1{regime_t = r} ( c_r + γ_r ec_{t−1} + δ_r Δx_{t−1} + θ_{r,0} Δf_t
       + θ_{r,1} Δf_{t−1} + φ_{r,0} Δq_t + φ_{r,1} Δq_{t−1} ) + ε_t
ec_{t−1} = x_{t−1} − β1 − β2 f_{t−1} − β3 q_{t−1}
regime_t = 1 if s_{t−1} ≤ τ, else 2
```

- Threshold variable (proposal): `s_{t−1} = f_{t−1} − f_{t−5}`, the year-on-year
  change of foreign demand, so that regime 1 is "foreign demand collapsing" and the
  demand elasticities `θ_1` may be larger, as in large shocks. Alternative: threshold
  on `ec_{t−1}` itself (asymmetric adjustment). Imports: same form with `d` and
  `p_m − p_d`, threshold on the year-on-year change of `d`.
- Estimation inside each window: `β` from the linear long-run regression as in B2;
  then `τ` by grid search over the observed values of `s` that leave at least 15 %
  of the window's observations in each regime, minimising the sum of squared errors.
- Peso-problem caveat: the low regime holds few observations, and a 40-quarter rolling
  window may contain no collapse at all. If no grid point leaves the minimum share in
  each regime, B3 forecasts as B2 at that origin, and the number of such origins is
  reported.
- Forecasts iterate, with future regimes set by the simulated driver paths (the B1
  draws, or the European Commission scenario), so the regime can change inside the
  forecast.
- Hypotheses: H2 adds the pair C3 against B3 (two ways of adding nonlinearity to the
  same equations: a threshold versus machine learning on the errors), and H6: B3 beats
  B2.

Assumptions: two regimes, with the switch observed (not latent, unlike Markov
switching); long-run elasticities the same in both regimes; Gaussian errors with a
regime-specific variance.

### 8.4 No leakage: everything is fitted inside each estimation window

Rule (Tatu, 2026-12-11): at each origin, every quantity estimated from data is
estimated only from observations that lie inside that origin's estimation window
(expanding or rolling) and were published by the origin's data cut-off. This
includes:

| What | How it is kept inside the window |
|---|---|
| Standardisation and scaling (A2, A3, C1, C2, C3 inputs) | Means and standard deviations from the training window; the same values are applied to validation and forecast inputs. |
| Principal components, factor loadings (A2, A3) | Estimated in the window. |
| Hyperparameters (BVAR `λ, μ, δ`, pandemic `θ`, `ν`, ridge `κ`, tree and network settings, early stopping, `τ`) | Chosen with validation blocks at the end of the training window only. |
| Seasonal adjustment of monthly data | Run per origin on data up to the cut-off (one-sided); `features/pipeline.py` already refuses two-sided features as forecast inputs. |
| Averages and filters | Only trailing (one-sided) averages; quarterly averages of months use only months of that quarter already published. No centred moving averages or two-sided filters (for example Hodrick–Prescott). |
| Foreign-demand weights (BIS) | Only weight periods that end before the origin. |
| Import contents (input-output tables) | Only tables for years published by the origin. |
| Combination membership (section 4) and combination weights (H5) | Chosen at each origin from errors of forecasts whose target quarter was already published by that origin, not from the full backtest. |
| C3's error model | Trained only on errors whose outcome was published by the origin (an earlier origin's 8-quarter-ahead error is not known yet). |
| MASE scale | In-sample naive error at the origin (already so in `forecasting/models.py`). |

Diagnostics computed after the backtest (bias, Mincer–Zarnowitz, error spread) use
outcomes by design; they never feed back into a forecast.

Leakage that cannot be removed with one pinned vintage: the published history of the
targets has been revised and seasonally adjusted by Statistics Finland with data that
came later. This is stated in every result, as now.

Check in code: a test for every model that cuts the data at an origin, replaces every
value after the cut-off with random numbers, and requires the forecast at that origin
to be unchanged.

### 8.5 Updated competition

| Side | Models |
|---|---|
| Standard | A1, A2, B1 (Gaussian), B1-t (flagged: Student-t shocks), B1-OSV (flagged: outlier volatility), B2, B3 threshold ECM |
| Frontier | A3, C1, C2 candidates, C3 |
| Benchmark | univariate ensemble, unchanged |
| Regularised linear | D1 PCA-OLS, D2 ridge, D3 lasso (section 8.6) |
| Combinations | equal weights (headline), shrink-to-equal, trimmed mean, median |

### 8.6 Parsimony, and whether to add regularised linear and "old ML" models (Tatu, 2026-12-11; proposal)

Tatu's point: standard econometrics asks for parsimonious models; does that hold in
machine learning? Both sides control complexity, in different ways. Econometrics fixes
a small number of parameters in advance (few lags, few regressors chosen from
theory). Machine learning allows many parameters and then restricts them with
penalties, priors, early stopping, shallow trees or averaging, with the amount of
restriction tuned by validation. What matters for forecasting is the effective
complexity, and on a short quarterly sample both must keep it low. Per model:

| Model | How complexity is kept down | Parsimonious in the classical sense? |
|---|---|---|
| Benchmark, A1 bridges, B2, B3 | Few regressors and lags fixed in advance | Yes |
| B1 BVAR (and -t, -OSV) | Many coefficients, shrunk by the Minnesota and sum-of-coefficients priors | No, parsimony comes from the prior |
| A2 dynamic factor model | Many series summarised by two factors | Yes, in the factors |
| A3 pre-selection, factors, MRF | LARS keeps `k` indicators, PCA keeps `r` factors, ridge in each leaf, forest averaging | Partly: the first two steps are parsimony, the forest is regularisation |
| C1 LSTM | Early stopping, ensembling of starts | No: thousands of weights, the main overfitting risk |
| C2 foundation hybrid | Pre-trained on other data; nothing fitted on ours (zero-shot) | Not applicable: few parameters fitted here, very many elsewhere |
| C3 boosting on errors | Shallow trees, learning rate, stopping | No, regularisation tuned by validation |

The reviewed literature supports this reading: "regularization via shrinkage is
essential to control model complexity, while introducing nonlinearities yields
limited improvements in predictive accuracy" (arxiv 2510.11008); "the standard
factor model remains the best regularization" (arxiv 2008.12477); for Thailand,
a small open economy, shrinkage-based regressions performed best at longer horizons
(arxiv 2509.14805); and the ECB three-step paper (A3) was tested against "a PCA-OLS model,
an elastic net, or a dynamic factor model" (quotes in
`notes/evidence/trade-forecasting-literature.md`).

Tatu chose on 2026-12-11: add D1–D3 (PCA-OLS, ridge, lasso); no support vector regression, plain random forest or k-nearest neighbours for now.

- **Add D, regularised linear regressions**, one direct equation per horizon on the
  same indicator panel as A3, all tuned inside each window:
  D1 PCA-OLS (`Δy_{t+h} = a + b Δy_t + c' G_t + e`, `G_t` the first `r` principal
  components), D2 ridge, D3 lasso. Pre-registered pairs: A3 against D1 and A3 against
  D3 (does the forest's nonlinearity add anything over shrinkage alone?), and D1
  against A2 (static against dynamic factors).
- **"Old ML" (support vector regression, plain random forest, k-nearest neighbours):**
  the 160 reviewed papers include tree methods (random forest, gradient boosting) for
  world trade, but no support vector regression result was extracted. Recommendation:
  not now. A plain random forest is already nested in the A3 comparison (MRF is its
  macro version), and every extra competitor enlarges the Holm family, which lowers
  the power of every test. Adding them later needs a targeted literature search first.
