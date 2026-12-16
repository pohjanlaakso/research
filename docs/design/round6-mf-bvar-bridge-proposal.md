# Round six proposal: mixed-frequency BVAR with fat tails, and bridge equations

Status: PROPOSAL for Tatu's approval (2026-12-16). Nothing below is coded, registered or run.
Asked for by Tatu on 2026-12-16 in the thread "Build mixed-frequency BVAR with fat tails":
one new BVAR that combines a mixed-frequency VAR (contender 4) with outlier-robust,
fat-tailed shocks (contender 5), run against the baseline B1-CPB-L2, plus bridge
equations (contender 10, model A1, registered in round one and never built).

Targets: export volume, import volume, export price, import price (round three's four
targets: published SA national accounts volumes and implicit deflators, log levels).

## 1. Summary

| Model | What it is | Role |
|---|---|---|
| **MF-OSV** | Monthly VAR in log levels with the baseline's 10 variables plus the monthly export and import price indices; quarterly variables are latent monthly series tied to the published quarters by averaging; shocks have stochastic volatility with occasional outliers | New challenger, tested against B1-CPB-L2 |
| **A1** | Equal-weight pool of small bridge equations (one or two monthly indicators each) | Challenger, tested against B1-CPB-L2 on nowcast and short horizons |
| **Q-OSV** | B1-CPB-L2 with outlier-augmented stochastic volatility instead of the pandemic scaling (the registered round-one variant B1-OSV, applied to today's baseline) | Reported only: splits MF-OSV's gain into the monthly part and the fat-tail part |

## 2. What the mixed-frequency part can gain at our cut-off

Our forecast for origin T is made at the end of the month in which quarter T's national
accounts are published (two months after the quarter ends). The table below is computed
from the pinned vintages by `forecasts/competition/r6/release_lags.py` (output in
`forecasts/competition/r6/release_lags.txt`), with the same release-lag rule every backtest
uses. At the latest origin, 2026Q3, the cut-off month is 2026-11:

| Monthly series | Release lag (months) | Last month seen | Months of quarter T+1 seen |
|---|---|---|---|
| Export and import price indices (`price_x`, `price_m`) | 0 | 2026-10 | 1 |
| Real effective exchange rate (`reer`) | 1 | 2026-09 | 0 |
| Customs values, CPB world trade and euro-area imports, IP of China, Germany, Norway, Poland, US | 2 | 2026-08 | 0 |
| IP of Finland, UK, Netherlands, Sweden | 3 | 2026-07 | 0 |

What this means, plainly:

1. **Most indicators do not even cover quarter T at the cut-off.** Series with lags of 2
   and 3 months miss the last one or two months of quarter T. Today's baseline throws the
   published months away: it fills the whole of quarter T for those indicators with an
   AR(1) on their quarterly growth (`fill_edge` in `forecasting/competition/models.py`).
   The mixed-frequency VAR uses the published months instead. This is the main
   mechanical gain, and it is indirect: the targets for quarter T are already published,
   so a better quarter-T value of an indicator only helps through the VAR's dynamics.
2. **Only the price indices reach into the new quarter** (one month of T+1). That gives a
   direct nowcast gain on the export and import deflators. The price indices cover goods
   only, the deflators goods and services, so the gain is partial.
3. **Nothing reaches into T+1 for volumes.** At our cut-off the mixed-frequency part can
   at best help volume nowcasts a little through point 1. This repeats the B1-RE finding
   (no B1 monthly series has a month of T+1 at the cut-off), which held because the price
   indices were not in B1.
4. **Faster indicators or a later forecast date are needed for a real volume gain.**
   Either (a) forecast later in the quarter (Tatu's decision of 2026-12-08 was to forecast
   monthly: at the second and third month after the cut-off, the lag-1 and lag-2 series add
   months of T+1, which only a mixed-frequency model can use), or (b) add indicators
   published within a month. Candidates to probe, with their timing to be checked from
   their sources before any use: business-survey export orders, Tax Administration VAT
   data (already in the trade monitor), port or freight volumes. Proposed here: (a) is
   reported (section 6), (b) is a separate data probe after this round.

## 3. MF-OSV: the model

### 3.1 Variables and frequency

Monthly time index τ. The vector `z_τ` holds n = 12 variables in log levels:

- Observed monthly (6): CPB-based foreign demand `fdem_cpb`, real effective exchange rate,
  Finnish IP, CPB world trade (as in B1-CPB-L2, now at monthly frequency instead of
  quarterly averages), plus the monthly export price index and import price index
  (V08, V09 of the variable screen; the only series that reach into quarter T+1).
- Latent monthly versions of the 6 quarterly series: export volume, import volume, export
  deflator, import deflator, import demand `d_imp`, relative import price `rel_pm` (as
  B1-CPB-L2).

Why the price indices are included: without them the model has no information about the
new quarter at our cut-off (section 2). They are the same series as the approved
three-variable add-on (round five) uses, so this does not test a new variable choice.

### 3.2 Monthly VAR and the link to quarterly data

```
z_τ = c + A_1 z_{τ−1} + … + A_p z_{τ−p} + u_τ ,      p = 6 months (= the baseline's 2 quarters)
```

Observation equations (a state-space model):

- Monthly series i, published month τ:  `y_{i,τ} = z_{i,τ}`. Months after its release edge
  have no observation (the ragged edge is just missing data).
- Quarterly series j, in the third month τ of quarter t:
  `y_{j,t} = (z_{j,τ} + z_{j,τ−1} + z_{j,τ−2}) / 3`. No observation in the other months.

The quarterly value is the mean of the three monthly log levels (log of the geometric mean
of the monthly levels). That is an approximation for volumes and deflators, which are
arithmetic sums and ratios of monthly flows; the error is second order for smooth series.
Forecasts of quarter t are the same average of the forecast months.

### 3.3 Shocks: outlier-augmented stochastic volatility (SVO)

As the registered B1-OSV (settings.toml), at monthly frequency:

```
u_τ = B^{-1} D_τ ε_τ ,   ε_τ ~ N(0, I_n) ,   B unit lower triangular
D_τ = diag( o_{1,τ} exp(h_{1,τ}/2), …, o_{n,τ} exp(h_{n,τ}/2) )
h_{i,τ} = h_{i,τ−1} + η_{i,τ} ,   η_{i,τ} ~ N(0, φ_i)            (random-walk log volatility)
o_{i,τ} = 1 with probability 1 − p_i ;  o_{i,τ} ~ U(2, 20) with probability p_i
```

- `h` captures persistent changes in volatility; `o` captures one-off outliers (the
  pandemic months, for example) that would otherwise inflate `h` for years.
- The baseline's pandemic scaling (s0, s1, s2, ρ) is dropped: SVO replaces it, as in the
  registered B1-OSV.
- Fat tails: given h, the shock is a scale mixture of normals (normal most months, scaled
  up 2 to 20 times in outlier months), so the predictive distribution has fatter tails than
  a Gaussian VAR.

### 3.4 Priors

- **Coefficients**: Minnesota prior, equation by equation (independent normal, needed
  because SV breaks the conjugate inverse-Wishart setup of the baseline). Own first lag
  mean 1 (log levels), all other lags 0. Variance of lag l of variable k in equation i:
  `λ² / l² · σ_i² / σ_k²`, with σ the residual standard deviations of AR(1)s fitted in the
  estimation window. Constant: flat (very wide normal).
- **Sum-of-coefficients and single-unit-root** priors as in the baseline, written as
  dummy observations with weights μ and δ, built from the window's first p months.
- **Hyperparameters λ, μ, δ**: the baseline picks them by maximising the closed-form
  marginal likelihood, which does not exist here. Proposal: give them hyperpriors and
  sample them inside the Gibbs sampler (the hierarchical approach of Giannone, Lenza and
  Primiceri): Gamma with mode 1 and standard deviation 1 for μ and δ (as quoted in
  `notes/evidence/round3-sources.md` for their long-run prior paper), and for λ a Gamma
  with mode 0.2 and standard deviation 0.4. **Flag**: the λ values are the ones I believe
  their 2015 paper uses; the quote will be fetched and saved before registration, and if it
  cannot be confirmed they are labelled as our own choice.
- **B** (contemporaneous relations): normal, mean 0, variance 10 (diffuse).
- **φ_i** (volatility of volatility): inverse gamma, tight so that volatility moves
  slowly; values taken from the Cleveland Fed SVO paper and quoted before registration
  (decision D4). Initial `h_{i,0}`: normal around the log residual variance of the AR(1).
- **p_i** (outlier probability): Beta(2.5, 117.5). This is the paper's SVO rule (prior mean
  one outlier every 4 years, prior weight of 10 years of observations) applied directly
  in months: mean 2.5/120 = 1/48 per month. The quarterly B1-OSV used the same rule
  converted to quarters, Beta(2.5, 37.5).

### 3.5 Estimation (Gibbs sampler, per origin and window)

Each sweep draws, in order:

1. The latent monthly paths of the quarterly variables and the missing months of the
   monthly ones, given everything else: simulation smoother on the state-space form
   (Durbin–Koopman).
2. The VAR coefficients, equation by equation, given the completed data and volatilities
   (generalised least squares with the prior; the full-conditional version of the
   triangular algorithm).
3. B, the log volatilities h (Kim–Shephard–Chib mixture approximation and a state-space
   smoother), φ.
4. The outlier states o and probabilities p.
5. λ, μ, δ by a random-walk Metropolis step (their conditional density depends only on the
   drawn coefficients).

5,000 draws after 1,000 burn-in, as registered for B1-OSV; convergence diagnostics
(effective sample size of λ and of the step-1 forecasts) reported per origin.

### 3.6 Forecasts

From each kept draw: simulate h forward as a random walk and draw future outliers with
probability p_i (so the bands include outlier risk), simulate the VAR forward from the
end of the data, average months into quarters, and take steps 1 to 13 after quarter T.
Points are medians of the draws, intervals quantiles, as B1.

### 3.7 Assumptions (to be listed in the final report)

- Linear dynamics in log levels, constant coefficients; cointegration left to the priors.
- Monthly latent paths of national-accounts series follow the same VAR as the indicators.
- Quarterly = mean of monthly log levels (approximation, section 3.2).
- Volatility changes slowly (random walk) apart from rare outliers; outliers are
  independent across variables (no common outlier month).
- Hyperpriors as in section 3.4.

## 4. A1: bridge equations

As registered in round one (`settings.toml [models.A1]`, design `docs/design/trade-models-v2.md`
section A1), adapted to the round-three targets. For each target and each set S of one or two
indicators from its pool:

```
Δy_t = β0 + α Δy_{t−1} + Σ_{i∈S} Σ_{l=0..1} β_{i,l} Δx^Q_{i,t−l} + ε_t ,   ε_t ~ N(0, σ_S²)
```

Quarterly log growth, OLS on the estimation window; `x^Q` is the quarterly mean of the
monthly indicator (log).

Pools (from the registered A1 indicator list, matched to the new price targets):

| Target | Indicators | Equations (k + k(k−1)/2) |
|---|---|---|
| Export volume | Customs export value deflated by the export price index; CPB world trade; CPB euro-area imports; IP of Finland, Germany, Sweden, US | 7 + 21 = 28 |
| Import volume | Customs import value deflated by the import price index; the same six others | 28 |
| Export price | export price index; import price index; real effective exchange rate | 3 + 3 = 6 |
| Import price | the same three | 6 |

- Missing months (to the end of quarter T+1 and beyond): filled by the registered auxiliary
  monthly BVAR (6 lags, Minnesota, tightness by marginal likelihood) on the target's pool,
  fitted in the window. It is deliberately separate from MF-OSV so the two challengers do
  not share errors.
- Steps beyond 1: iterate the equation, feeding back Δŷ and the auxiliary BVAR's indicator
  path.
- Point: equal-weight mean of the pool. Density: equal-weight mixture of the equations'
  predictive draws (residual variance plus indicator uncertainty by simulation).
- Deflating Customs values by the price index is new (round one targeted values); **flag**.

Assumptions: linear, constant coefficients, equal weights; the auxiliary BVAR captures the
indicators' monthly dynamics. Bridge equations are a nowcasting tool: beyond a few
quarters they reduce to the auxiliary BVAR plus a regression, so A1 is tested on nowcast
and short horizons only, medium reported.

## 5. No leakage

Everything is fitted inside each origin's estimation window on data published by its
cut-off: priors' σ from in-window AR(1)s, dummy observations from the window's first
months, hyperparameters sampled per origin, Customs seasonal adjustment by STL per origin
(as today), OLS per origin. No standardisation or averaging uses data outside the window.
The existing leakage test (data after the cut-off replaced by random numbers must leave the
forecast unchanged) is run on MF-OSV, Q-OSV and A1.

## 6. Scoring fairly

The 2012Q4–2026Q3 origins have been reused heavily: the baseline B1-CPB-L2 itself was
chosen on them, and round four's holdout has been scored. Proposal, in two stages:

**Stage 1, backtest (provisional).** Register all specifications above before running
anything. Score on the usual expanding-window origins 2012Q4–2026Q3 (rolling window
reported). Since the challengers are fixed before any result and the baseline was selected
on these origins, the bias favours the baseline: a challenger win here means more than a
loss. Tests: one-sided DM-HLN with Holm per comparison (settings.toml), MF-OSV vs B1-CPB-L2
on 4 targets × 3 groups (12 tests); A1 vs B1-CPB-L2 on 4 targets × nowcast and short (8
tests). The round-four ratio rule is reported alongside. Density: CRPS from the draws and
80% coverage, with a one-sided CRPS DM test for MF-OSV vs B1-CPB-L2 as a separate family
(its main claimed gain is better bands). A stage-1 win makes the model a candidate in the
final report, labelled provisional.

**Stage 2, new quarters (decisive).** As round five: an append-only log of forecasts from
origin 2026Q3 on, scored on each first release, decided after 8 new quarters (first release
of 2028Q3) on nowcast and short groups. Eight quarters give little power, which the final
report will say.

**Reported, not decisive:** Q-OSV vs B1-CPB-L2 (fat-tail part) and MF-OSV vs Q-OSV
(monthly part); MF-OSV and A1 vs the univariate benchmark and vs A2 (our best nowcast
model); MF-OSV re-forecast one and two months after the cut-off (monthly cadence, section 2,
point 4) against B1-CPB-L2, whose forecast does not change then.

## 7. Cost and plan

- MF-OSV is the expensive one: a few thousand Gibbs sweeps per origin, each with a
  simulation smoother over about 26 years of months. My rough guess (not measured) is
  minutes per origin, so hours per window: it would run in a GitHub Actions workflow like
  the LSTM backtest. A1 and Q-OSV are cheap.
- Steps after approval: register (settings_r6.toml + hypotheses, frozen before results);
  build with tests (known-answer test: with no missing data, no outliers and constant
  volatility the sampler must reproduce a conjugate BVAR posterior); leakage test; run;
  report; one PR when the round is finished.

## 8. Decisions for Tatu

| # | Decision | Recommendation |
|---|---|---|
| D1 | Include the monthly export and import price indices in MF-OSV (the only series that reach the new quarter) | Yes |
| D2 | Shocks: SVO (registered B1-OSV), no Student-t variant this round | SVO only; Student-t stays a flagged alternative |
| D3 | Hyperparameters λ, μ, δ sampled with hyperpriors (no closed-form marginal likelihood) | Yes, values as section 3.4 once the λ quote is saved |
| D4 | Volatility of volatility φ_i | Inverse gamma with a tight prior so volatility moves slowly, the values to be taken from the Cleveland Fed SVO paper and quoted before registration |
| D5 | p = 6 monthly lags (matches the baseline's 2 quarters) | Yes |
| D6 | A1 pools as in section 4, Customs values deflated by price indices | Yes |
| D7 | A1 tested on nowcast and short only | Yes |
| D8 | Two-stage scoring: backtest provisional, 8 new quarters decisive | Yes |
| D9 | CRPS as a registered density test for MF-OSV | Yes |
| D10 | Q-OSV and the later-cut-off forecasts reported, not tested | Yes |
| D11 | A data probe for faster indicators after this round | Yes, as a separate thread |
