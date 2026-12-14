# Round two: machine-learning competitors (proposal for Tatu's approval)

Status: approved by Tatu on 2026-12-14 (all three decisions in section 4). Registered in
`forecasting/competition/settings_r2.toml` and hypotheses H-0241 to H-0612 before any result.
Toto: no "Toto 2.0" open checkpoint could be confirmed, so Toto Open Base 1.0 is registered. Every model below would
join the competition as its own competitor, forecast every horizon (steps 1 to 13) for the
four targets, and face the same pre-registered head-to-head tests and the same real-time
combination rule as the standard models (design v5, `docs/design/trade-models-v2.md`).

## 1. Where round one stands

- Built and scored in round one: C3 (gradient boosting on B2's errors), D1 to D3
  (principal-components, ridge and lasso regressions on the indicator panel) and E1
  (unobserved components). Their error ratios to the benchmark are in
  `notes/2026-12-11-competition-round1-forecast.md` and on the report page.
- Registered in design v5 but not built: A3 (three-step machine learning ending in the
  macroeconomic random forest), C1 (LSTM on the monthly panel) and C2 (foundation-model
  slot). They were left out of round one to get a forecast out quickly; that was a
  choice, not a finding about them.

## 2. Proposed candidates

Notation: `y_t` is the target in log levels at quarter `t`, `Δ_h y_{T+h} = y_{T+h} − y_T`,
`T` the forecast origin, `x_m` the monthly indicator panel published by the origin's
cut-off, `W_T` the estimation window (expanding, or the last 40 quarters for the rolling
check). Every model is direct: one fit per horizon group or per step, so no forecast is
fed back as an input.

### A3. Three-step machine learning (registered; build as designed)

1. Least angle regression on `W_T` picks `k` indicators (quarterly averages of `x_m`).
2. Principal components of those `k` give factors `G_t` (scaled inside `W_T`).
3. Macroeconomic random forest: `Δ_h y_{t+h} = X_t' β_t + ε`, `X_t = (1, Δy_t, G_t)`,
   `β_t` from a forest that splits on state variables `S_t` (lags of `X_t`, trend) and fits
   a ridge regression in each leaf; `β_t` is the average over trees.

Assumptions: a few indicators carry the signal; the coefficients may change with the state
of the cycle. Safeguards: `k`, `r` and forest settings chosen by time-ordered validation
on the last origins inside `W_T`; no random splits; scaling and PCA fitted on `W_T` only.

### C1. Regularised recurrent network (registered; build as designed, tiny)

One LSTM layer (hidden 8 or 16, dropout 0.2, as registered) on an unrestricted-MIDAS
layout: input at quarter `t` is the three monthly values of each indicator plus `Δy_t`;
output is the vector of `Δ_h y_{t+h}` for all 13 steps (multi-output, direct).
Ensemble of 10 random starts; early stopping on the last origins inside `W_T`.

Assumptions: nonlinear, state-dependent responses that the linear models miss.
Risk: about 140 quarterly observations at most; the ensemble and early stopping are
the only defence, so it is the model most likely to overfit. Safeguards: as A3, plus
seeds fixed and recorded.

### C2. Pretrained time-series foundation models (registered slot; candidates to fix)

Two uses, each a separate competitor per candidate model:

- **C2-zero**: zero-shot. The model gets `y_t` for `t ≤ T` (and, where the model takes
  them, the monthly indicators as covariates) and returns the 13-step forecast
  distribution. No training on our data.
- **C2-hybrid** (as registered): the model forecasts B1's own past one-step errors, and
  the forecast is B1 plus the predicted error path.

Candidates to choose from at registration (open weights, run inside GitHub Actions):
Chronos-2, TimesFM (2.5 or 3.0), Moirai 2 and Toto 2.0; Mistral's model (Timestral)
if its weights or API are available then. Each exact version and weight checksum is
pinned before any result. Needs a sources PR allowing the weight host for the backtest
workflow.

Assumptions: patterns learned from many series transfer to Finland's trade. Point and
interval forecasts come straight from the model's predictive quantiles, which also gives
the combination the predictive density the registered linear pool needs.

### F1. Gradient boosting on mixed-frequency features (new)

LightGBM-style boosted trees, one model per horizon group, target `Δ_h y_{T+h}`;
features: the latest three monthly values of each indicator (ragged edge filled only
with what is published by the cut-off), `Δy_T`, `Δy_{T−1}`, and year-on-year changes.
Shallow trees (depth 2 to 3), strong shrinkage, early stopping on time-ordered validation
inside `W_T`. Differs from C3 in that it forecasts the target directly from the monthly
data instead of correcting B2.

### F2. Quantile regression forest (new)

Random forest on the F1 features with leaf-level quantiles, so the 80% interval comes
from the model rather than from past errors. Tested against the combination's empirical
intervals on coverage, which is the round-one weak spot.

### F3. Sparse-group lasso MIDAS (new)

`Δ_h y_{T+h} = α + Σ_j Σ_l β_{j,l} x_{j,m−l} + ε`, with the lags of each indicator
grouped and penalised by the sparse-group lasso, so whole indicators drop out and the
lag shape stays smooth (Legendre polynomial weights). Penalty chosen by time-ordered
validation inside `W_T`. A regularised, interpretable machine-learning benchmark for
the monthly data.

## 3. The foundation-model contamination risk

The foundation models were pretrained on large public collections of time series. If
Finland's national accounts or close relatives (Eurostat or OECD trade series) were in
that data, a backtest from 2012 lets the model "remember" outcomes it should not know,
and its scores look better than they are. Proposed handling:

1. Record each candidate's stated training-data cut-off and corpus at registration.
2. Report C2 scores separately for origins after the cut-off (clean, few) and before it
   (possibly contaminated), and base the registered C2 tests on the clean origins only.
3. Prefer candidates whose published corpora exclude macroeconomic national-accounts
   series, where that can be checked.

## 4. Competition, build order and approvals

- Every candidate competes head to head with B1 and the benchmark at every horizon,
  with the same DM-HLN tests and Holm families; new hypotheses are registered before any
  result, as before.
- Build order proposed: C2 (fast to run, fills the density gap), A3, F1/F2, F3, C1 last.
- Decisions needed from Tatu: (a) approve this candidate list, or strike or add models;
  (b) approve the C2 contamination handling in section 3; (c) approve a sources PR that
  allows the model-weight host for the backtest workflow.
