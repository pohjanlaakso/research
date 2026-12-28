# Forecast methods: how the first round was produced

Round `2026-12-08_342d393c`, origin 2026Q3, targets 2026Q4–2029Q4. Code: `forecasting/models.py`
(models, ensemble), `forecasting/metrics.py` (scores, DM test), `scripts/run_forecasts.py`
(the round), `scripts/backtest.py` and `forecasting/report.py` (backtest, figures). Fitted
parameters below are written by `forecasts/reports/r2026-12-08_342d393c.py` into
`results/results.json` (`fc.2026-12-08_342d393c.<target>.params.*`).

This page describes the models as built. It does not change them. Section 8 lists every
assumption, including the ones Claude made without asking.

## 1. Data and transformation

Targets, one series at a time ($y_t$, EUR million per quarter):

| target | series | selection |
|---|---|---|
| `FI_EXP_VOL_SA` exports of goods and services, volume (reference year 2015 prices) | `FI_QNA_EXP_Q` | P6K, `kausitvv2015` |
| `FI_EXP_VAL_SA` exports, current prices | `FI_QNA_EXP_Q` | P6K, `kausitcp` |
| `FI_IMP_VOL_SA` imports, volume | `FI_QNA_IMP_Q` | P7R, `kausitvv2015` |
| `FI_IMP_VAL_SA` imports, current prices | `FI_QNA_IMP_Q` | P7R, `kausitcp` |

- Statistics Finland's published seasonally and working-day adjusted series (SA+WDA),
  vintage 2026-11-27, sample 1990Q1–2026Q3. No own seasonal adjustment is applied to
  these targets. The repo's own X-13ARIMA-SEATS spec (`features/seasonal.py`: `transform{function=auto}`,
  `regression{aictest=(td easter)}`, `automdl{}`, `outlier{}`, `seats{}`) is only for
  series that have no published SA version.
- Every model works on log levels $x_t = \ln y_t$, $t = 1,\dots,T$. No outlier
  dummies, no break dummies, no sample trimming.
- Forecast horizon: from $T+1$ to Q4 of (year of $T+1$) + 3, so $h = 1,\dots,H$ with $H = 13$ now.

## 2. Models

All errors $\varepsilon_t \sim \text{i.i.d. } N(0,\sigma^2)$ in logs. The ARIMA family
is estimated by exact Gaussian maximum likelihood (statsmodels `ARIMA`, state-space
form, Kalman filter), with stationarity and invertibility enforced. "Drift" is
statsmodels `trend="t"` with $d=1$, which is a constant $\mu$ in $\Delta x_t$.

**naive** (benchmark), random walk, ARIMA(0,1,0):
$$\Delta x_t = \varepsilon_t,\qquad \hat x_{T+h|T} = x_T.$$

**drift** (benchmark), random walk with drift, ARIMA(0,1,0) + constant:
$$\Delta x_t = \mu + \varepsilon_t,\qquad \hat x_{T+h|T} = x_T + h\hat\mu.$$

**ar**, ARIMA($p$,1,0) + drift, $p \in \{1,2,3,4\}$ chosen by minimum AIC
($\mathrm{AIC} = -2\ln\hat L + 2k$) at each origin:
$$\Delta x_t = \mu + w_t,\qquad w_t = \sum_{i=1}^{p}\phi_i w_{t-i} + \varepsilon_t.$$

**arima**, ARIMA(1,1,1) + drift, fixed order:
$$\Delta x_t = \mu + w_t,\qquad w_t = \phi w_{t-1} + \varepsilon_t + \theta\varepsilon_{t-1}.$$

For the ARIMA family the $h$-step forecast of $\Delta x$ follows from the recursion with
future $\varepsilon = 0$, and $\hat x_{T+h|T} = x_T + \sum_{j=1}^{h}\widehat{\Delta x}_{T+j|T}$.

**ets**, ETS(A,Ad,N) on logs: additive error, additive damped trend, no seasonality
(statsmodels `ETSModel`, error-correction form):
$$
\begin{aligned}
x_t &= \ell_{t-1} + \phi b_{t-1} + \varepsilon_t\\
\ell_t &= \ell_{t-1} + \phi b_{t-1} + \alpha\varepsilon_t\\
b_t &= \phi b_{t-1} + \beta\varepsilon_t
\end{aligned}
\qquad
\hat x_{T+h|T} = \ell_T + (\phi + \phi^2 + \dots + \phi^h)\, b_T .
$$
Estimated by maximum likelihood with initial states $\ell_0, b_0$ as free parameters.
statsmodels default bounds: $0<\alpha<1$, $0<\beta<\alpha$, $0.8 \le \phi \le 0.98$.

## 3. Fitted parameters at origin 2026Q3

From `results/results.json` (`params.*`), log levels. $\mu$ is per quarter (0.01 ≈ 1% a quarter).

| target | drift $\hat\mu$ | ar: $p$, $\hat\phi_1..\hat\phi_p$ | arima $\hat\phi,\hat\theta$ | ets $\hat\alpha,\hat\beta,\hat\phi$ |
|---|---|---|---|---|
| exports, volume | 0.0104 | 1: −0.207 | −0.186, −0.022 | 0.776, 0.0001, **0.98** |
| exports, value | 0.0130 | 2: −0.031, 0.135 | −0.674, 0.596 | 0.970, 0.0001, **0.98** |
| imports, volume | 0.0090 | 4: 0.017, 0.192, 0.057, −0.236 | 0.619, −0.565 | 0.906, 0.180, **0.80** |
| imports, value | 0.0130 | 4: 0.147, 0.213, 0.013, −0.257 | 0.492, −0.309 | 0.960, 0.327, **0.80** |

Bold: the ETS damping parameter sits on a bound (upper for exports, lower for imports),
so the bound, not the data, sets it. For exports $\hat\beta \approx 0$: the trend is
almost fixed at its initial value. The ARIMA(1,1,1) fits for exports value and imports
volume have $\hat\phi \approx -\hat\theta$, near cancellation, so that model is close to
a random walk with drift there.

The estimates are numerically fragile. The optimiser's result moves in the 4th–6th
significant digit with the CPU's BLAS kernel, and backtest p-values moved by up to 0.01
between the session and GitHub's runners. The report script therefore pins the
OpenBLAS kernel and threading (`OPENBLAS_CORETYPE=Haswell`, one thread) so that CI
recomputes the same numbers. The logged forecasts in `forecasts/log.csv` were made
before this pin. Even pinned, CI runners still differed by up to 1e-4 relative (in ETS-based
DM p-values), so backtest and parameter results carry a recompute tolerance of 1e-3
(`docs/zero-trust.md`).

## 4. Forecast intervals

Points and bounds are computed for $x$ and then exponentiated, so the level point
$\hat y_{T+h} = \exp(\hat x_{T+h|T})$ is the **median** under log-normality (no
$e^{v_h/2}$ mean correction).

Central $(1-a)$ interval, $a \in \{0.20, 0.05\}$:
$$\Big[\exp\big(\hat x_{T+h|T} - z_{1-a/2}\sqrt{v_h}\big),\ \exp\big(\hat x_{T+h|T} + z_{1-a/2}\sqrt{v_h}\big)\Big],\quad z_{0.90}=1.2816,\ z_{0.975}=1.9600 .$$

- ARIMA family: $v_h = \hat\sigma^2\sum_{j=0}^{h-1}\psi_j^2$, where $\psi_j$ are the MA($\infty$)
  weights of $x_t$ (the integrated process). Naive and drift: $v_h = h\hat\sigma^2$.
- ETS(A,Ad,N), statsmodels' analytic (`method="exact"`) variance:
  $$v_h = \hat\sigma^2\Big[1 + \sum_{j=1}^{h-1} c_j^2\Big],\qquad c_j = \alpha + \beta\,\frac{\phi(1-\phi^j)}{1-\phi},$$
  with $\hat\sigma^2$ the in-sample mean squared one-step error.
- Parameter uncertainty is ignored in every model: the intervals treat $\hat\mu, \hat\phi, \hat\theta, \hat\alpha, \hat\beta$ as known.

## 5. Ensemble

Members $M = \{\text{ar}, \text{arima}, \text{ets}\}$; the benchmarks are not members.
Equal weights, in **levels**, for the point and for each interval bound $q \in \{\text{lo80},\text{hi80},\text{lo95},\text{hi95}\}$:
$$\hat y^{\,\text{ens}}_{T+h} = \frac{1}{3}\sum_{m\in M}\hat y^{\,m}_{T+h},\qquad q^{\text{ens}}_{T+h} = \frac{1}{3}\sum_{m\in M} q^{m}_{T+h}.$$
This is quantile averaging. It is not the quantile of the 1/3-1/3-1/3 mixture of the
members' distributions, which would be at least as wide. Its nominal coverage is not
guaranteed; only the backtest checks it.

## 6. Backtest design

- Rolling origin, **expanding window**: origins $o = $ 2012Q4, …, $T-1$ (2026Q2), 55 origins.
- At each origin every model is re-estimated on $x_1,\dots,x_o$ (including the AIC choice of
  $p$) and forecasts $h = 1,\dots,13$. Forecasts whose target quarter is after $T$ are
  dropped, so $n_h = 56 - h$ (55 at $h=1$, 43 at $h=13$).
- Truth is the **same vintage** (2026-11-27), not what was published at the time. This is a
  pseudo out-of-sample test; it flatters every model. Real-time scoring against first and
  latest release (`scripts/score_forecasts.py`) starts once more vintages exist.
- Errors in levels: $e_{o,h} = y_{o+h} - \hat y_{o+h|o}$.

## 7. Metrics

Per target × model × horizon, over the $n_h$ origins:

- **MASE** (headline): scale at origin $o$ is the in-sample mean absolute one-step change in levels,
  $$s_o = \frac{1}{o-1}\sum_{t=2}^{o}|y_t - y_{t-1}|,\qquad \mathrm{MASE}_h = \frac{1}{n_h}\sum_o \frac{|e_{o,h}|}{s_o}.$$
  The scale is one-step for every $h$, so MASE grows with $h$ even for a good model.
- **Coverage** (headline 80%): $\frac{1}{n_h}\sum_o \mathbf 1\{\text{lo}_{o,h} \le y_{o+h} \le \text{hi}_{o,h}\}$; same for 95%.
- **RMSE**, $\sqrt{\tfrac{1}{n_h}\sum_o e_{o,h}^2}$, and the ratio to naive's RMSE on the same origins.
- ME, MAE, mean 80% width, **Winkler score** $(\text{hi}-\text{lo}) + \tfrac{2}{a}\big[(\text{lo}-y)\mathbf 1\{y<\text{lo}\} + (y-\text{hi})\mathbf 1\{y>\text{hi}\}\big]$ with $a = 0.2$,
  and directional accuracy $\mathbf 1\{\operatorname{sign}(y_{o+h}-y_o) = \operatorname{sign}(\hat y_{o+h|o}-y_o)\}$.
- **Diebold–Mariano** vs naive, squared-error loss, $d_o = e^{m\,2}_{o,h} - e^{\text{naive}\,2}_{o,h}$, $n = n_h$:
  $$\hat\gamma_k = \frac{1}{n}\sum_{o}(d_o-\bar d)(d_{o-k}-\bar d),\quad \hat V = \frac{1}{n}\Big(\hat\gamma_0 + 2\sum_{k=1}^{h-1}\hat\gamma_k\Big),\quad \mathrm{DM} = \frac{\bar d}{\sqrt{\hat V}}.$$
  The long-run variance uses the rectangular (truncated) kernel at lag $h-1$, not Newey–West. Harvey–Leybourne–Newbold correction and Student-$t$:
  $$\mathrm{DM}^* = \mathrm{DM}\sqrt{\frac{n+1-2h+h(h-1)/n}{n}},\qquad p = 2\,\big[1 - F_{t,\,n-1}(|\mathrm{DM}^*|)\big].$$
  Not computed when $\hat V \le 10^{-20}\,\overline{d^2}/n$, that is zero up to floating-point rounding or negative (possible with the truncated kernel; the "n/a" cells) or $n < \max(8, h+2)$.
  The $p$-values are not adjusted for the many model × target × horizon comparisons.
- **Annual growth** in the note: growth of the mean of the four quarterly levels,
  $100\,(\bar y_Y/\bar y_{Y-1} - 1)$, mixing observed and forecast quarters where needed.

## 8. Assumptions

Decided by Tatu (2026-12-08, design PR #16): quarterly targets to Q4 of year + 3; published SA
where it exists; equal-weight ensemble; MASE + 80% coverage as headline; scoring against
first and latest release; monthly rounds; the benchmark/model families (naive, drift, AR,
ETS) as the design doc's default.

**Chosen by Claude without asking** (each can be changed):

1. The four targets: national accounts exports and imports of goods and services, volume and value.
2. Univariate models only: no indicators (CPB, Customs, UNIDO IIP, BIS EER, partner demand).
3. Log levels; Gaussian, homoskedastic, serially independent errors in logs.
4. Points are medians, not means (no log-normal bias correction).
5. Full sample from 1990Q1 with equal weight on all quarters; no dummies for 2009, 2020 or 2022.
6. Exact orders: AR $p \le 4$ by AIC; ARIMA(1,1,1) with drift fixed; ETS with additive damped trend
   and statsmodels' default bounds (which bind for $\phi$ in all four targets).
7. Drift in `ar` and `arima`, so their long-horizon paths extend the 1990–2026 average growth
   rate; `ets` has a damped trend instead.
8. Seasonal naive is not a benchmark (the targets are already SA).
9. Intervals ignore parameter uncertainty and model uncertainty.
10. Ensemble members exclude the benchmarks; averaging in levels, not logs; quantile
    averaging for the intervals.
11. Backtest: expanding window, first origin 2012Q4, same (latest) vintage as truth, errors
    and MASE scale in levels.
12. DM test against naive only, squared-error loss, truncated kernel, no multiple-testing adjustment.
13. Annual growth from the annual mean of SA quarters, no intervals for annual growth.
14. Numerical settings are statsmodels defaults (optimiser, start values, tolerances); the
    report pins the BLAS kernel for reproducibility (section 3).

## 9. Structural layer: the trade DSGE (added 2026-12-21)

Not a forecast competitor. A small two-sector open-economy model of Finland in the euro
area with imported intermediates, used to check the BVAR baseline (B1-CPB-L2) against a
structural long-run equilibrium and to run conditional scenarios on top of it. Full math,
calibration, priors, estimation and departures from the proposal: `dsge/README.md`.

Approval: Tatu approved the proposal ("Proposal: a trade-focused DSGE model for
Finland", decisions D1-D11) on 2026-12-21 and asked for it to be built while he was
away, with the recommended options. Choices made after that approval and not yet seen by
him are listed in `dsge/README.md` section 9 and in the note
`notes/2026-12-21-trade-dsge.md` (priors, shock count, number of estimated parameters,
hybrid trade-price curves, pandemic quarters as missing, diagonal foreign VAR).

## 10. Structural layer: the estimated Finland DSGE (added 2026-12-22)

Not a registered forecast competitor. A small open economy model with optimising and
hand-to-mouth households, sticky prices, wages, import and retail prices, capital,
foreign debt and imported inputs, estimated on 17 Finnish and foreign series. Full math,
priors, fixed numbers and choices: `findsge/README.md`.

Approval: Tatu approved the five build steps on 2026-12-22 (repair the script's energy
terms; gradual euro pass-through; import volumes and trade prices; wages, labour and
capital; Bayesian estimation with a backtest against the BVAR). The specification choices
inside those steps were not seen by him beforehand; they are listed for his review in
`findsge/README.md` section 5.

The backtest against B1-CPB-L2 is descriptive: no hypothesis was registered for it, so no
significance is claimed, and the model's structure was chosen with the full sample in view.
