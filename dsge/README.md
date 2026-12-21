# Trade DSGE for Finland: model, math and how to run it

A small two-sector open-economy model of Finland inside the euro area, built to (1) check
how close the BVAR baseline (B1-CPB-L2) stays to a structural long-run equilibrium and
(2) answer conditional questions: how much do changes in foreign demand, energy prices,
the euro, competitors' prices, the ECB rate or wages move exports, imports and their
prices next quarter, in the first and second year and at the end of the forecast horizon.

Exports, imports, export prices and import prices each have their own behavioural
equation. GDP is the expenditure identity that ties them to domestic demand.

Proposal and decisions: Claude Doc "Proposal: a trade-focused DSGE model for Finland"
(decisions D1-D11, approved by Tatu on 2026-12-21, recommended options taken).
Literature review: [literature/protocol.md](literature/protocol.md). Results and their
reading: the note `notes/2026-12-21-trade-dsge.md`. Every figure is in
`results/results.json` under `dsge.*`.

## 1. Structure

| Block | Variables | Equations |
| --- | --- | --- |
| Foreign (exogenous) | foreign demand `ystar` (CPB import volumes, BIS weights, as the BVAR); competitors' export prices `pcx_usd`; foreign export prices to Finland `pmx_usd`; energy price `pe_usd`; euro-dollar rate `e`; ECB three-month rate `i` | AR(1) for each in differences (rate in levels) with correlated innovations, estimated by OLS; euro prices are USD prices minus `e` |
| Trade | exports `x`, export price `px`, import price `pm`, intermediate imports `mint`, final-demand imports `mfin`, total imports `m` | behavioural, below |
| Production | tradable output `yT`, domestic demand `d` (= non-tradable output), tradable marginal cost `mcT`, productivity `aT` | |
| Domestic demand | consumption `c`, investment `inv`, government consumption `g`, real rate `r` | semi-structural |
| Prices and wages | non-tradable price `pN`, consumption deflator `pc`, GDP deflator `pY`, wage per employee `w` | |
| Accounting | GDP `y`, terms of trade `tot`, competitiveness `comp`, net exports `nx` | identities |

Shocks (16): six foreign innovations (Cholesky factors of the VAR's covariance; only
used jointly, never interpreted one by one), export market share `e_x`, export price
`e_px`, import price `e_pm`, import preference `e_m`, consumption `e_c`, investment
`e_inv`, government `e_g`, non-tradable price `e_pN`, wage `e_w`, productivity `e_a`;
plus a measurement error on GDP (the statistical discrepancy, inventories included).

Observed (16 series, quarterly, from 2000Q1): the six foreign series; exports, imports and
their deflators; private consumption, investment, government consumption, GDP (volumes);
the private consumption deflator; compensation per employee.

## 2. Variables and the long run

All model variables are log deviations from a deterministic drift: each observed series
enters as its quarterly log difference minus its mean inside the estimation window, so
every series keeps its own trend growth (for example a trend loss of export market share
is the difference between the drifts of `x` and `ystar`). Around those drifts the model
has six stochastic trends (foreign demand, the three foreign dollar prices, the euro-dollar
rate and domestic productivity); everything else error-corrects to them. The long-run
equilibrium is therefore a set of cointegrating relations (section 6) rather than a single
steady state, which is what the BVAR comparison needs.

## 3. Equations

Notation: lower-case are log deviations; $\Delta z_t = z_t - z_{t-1}$; $E_t$ is the
model-consistent expectation; Greek letters are parameters; $\varepsilon$ are shocks.

**Foreign block**

$$v_t = A v_{t-1} + C u_t,\quad v_t = (\Delta y^*_t, \Delta p^{\$}_{cx,t}, \Delta p^{\$}_{mx,t}, \Delta p^{\$}_{e,t}, \Delta e_t, i_t)',\quad A \text{ diagonal},\quad CC' = \Sigma_f$$

A is diagonal so that agents' expectations of one foreign variable do not depend on the
lags of the others: with a full VAR, reduced-form lag correlations (for example from the
ECB rate to future import prices) leaked into the scenarios through the forward-looking
price equations. $\Sigma_f$ is a full matrix, so foreign shocks stay correlated.

$$p_{cx,t} = p^{\$}_{cx,t} - e_t,\qquad p_{mx,t} = p^{\$}_{mx,t} - e_t,\qquad p_{e,t} = p^{\$}_{e,t} - e_t$$

**Exports** (CES demand from abroad, partial adjustment, market-share shock)

$$x_t = \rho_x x_{t-1} + (1-\rho_x)\left[y^*_t - \eta_x (p_{x,t} - p_{cx,t})\right] + z^x_t,\qquad z^x_t = \rho_{zx} z^x_{t-1} + \varepsilon^x_t$$

**Export price.** Target: weight $\omega$ on own marginal cost (producer-currency pricing),
$1-\omega$ on competitors' euro prices (pricing to market). Hybrid price curve: short-run
pass-through $\phi_x$ of target changes, a forward-looking (Calvo) term and error
correction $\kappa_x$ to the target, which gives long-run homogeneity.

$$p^*_{x,t} = \omega\, mc^T_t + (1-\omega)\, p_{cx,t}$$

$$\Delta p_{x,t} = \phi_x \Delta p^*_{x,t} + (1-\phi_x)\beta E_t \Delta p_{x,t+1} + \kappa_x (p^*_{x,t} - p_{x,t}) + \varepsilon^{px}_t$$

$$mc^T_t = \alpha_m p_{m,t} + (1-\alpha_m)(w_t - a_t)$$

**Import price** (incomplete short-run pass-through of foreign euro prices and energy)

$$p^*_{m,t} = (1-\theta_e) p_{mx,t} + \theta_e p_{e,t}$$

$$\Delta p_{m,t} = \phi_m \Delta p^*_{m,t} + (1-\phi_m)\beta E_t \Delta p_{m,t+1} + \kappa_m (p^*_{m,t} - p_{m,t}) + \varepsilon^{pm}_t$$

**Production and imports.** Tradable output serves exports and domestic demand;
non-tradable output equals domestic demand. Intermediate imports follow gross output of
each sector with its import intensity; final-demand imports follow import-intensity
weighted demand (Bussiere et al. 2013). One substitution elasticity $\sigma_m$.

$$d_t = \frac{s_c c_t + s_i inv_t + s_g g_t}{s_c + s_i + s_g},\qquad y^T_t = s_X x_t + (1-s_X) d_t$$

$$m^{int}_t = s_T y^T_t + (1-s_T) d_t - \sigma_m (p_{m,t} - p_{Y,t})$$

$$m^{fin}_t = \sum_{k\in\{c,g,inv,x\}} w_k k_t - \sigma_m (p_{m,t} - p_{c,t}) + z^m_t,\qquad z^m_t = \rho_{zm} z^m_{t-1} + \varepsilon^m_t$$

$$m_t = \lambda m^{int}_t + (1-\lambda) m^{fin}_t$$

**Domestic demand** (semi-structural: error correction to GDP, real-rate effect)

$$r_t = i_t - E_t \Delta p_{c,t+1}$$

$$c_t = \rho_c c_{t-1} + (1-\rho_c) y_t - \sigma_c r_t + \varepsilon^c_t,\qquad inv_t = \rho_i inv_{t-1} + (1-\rho_i) y_t - \sigma_i r_t + \varepsilon^{inv}_t$$

$$g_t = \rho_g g_{t-1} + (1-\rho_g) a_t + \varepsilon^g_t,\qquad a_t = a_{t-1} + \varepsilon^a_t$$

**GDP identity** (nominal shares normalised to sum to one, $s_y = s_c+s_i+s_g+s_x-s_m$; the
GDP observation carries a measurement error, the statistical discrepancy including
inventories)

$$y_t = \frac{s_c c_t + s_i inv_t + s_g g_t + s_x x_t - s_m m_t}{s_y}$$

**Domestic prices and wages**

$$\Delta p_{N,t} = \beta E_t \Delta p_{N,t+1} + \kappa_N\left[(1-\alpha_N)(w_t - a_t) + \alpha_N p_{m,t} - p_{N,t}\right] + \varepsilon^{pN}_t$$

$$p_{c,t} = (1-\omega_c) p_{N,t} + \omega_c p_{m,t},\qquad p_{Y,t} = \frac{(s_c+s_i) p_{c,t} + s_g p_{N,t} + s_x p_{x,t} - s_m p_{m,t}}{s_c+s_i+s_g+s_x-s_m}$$

$$\Delta w_t = \zeta_w \Delta w_{t-1} + (1-\zeta_w)\Delta p_{c,t} - \mu_w (w_{t-1} - p_{Y,t-1} - a_{t-1}) + \varepsilon^w_t$$

**Derived**: $tot_t = p_{x,t} - p_{m,t}$; $comp_t = p_{x,t} - p_{cx,t}$;
$nx_t = s_x(x_t + p_{x,t}) - s_m(m_t + p_{m,t}) - (s_x - s_m)(y_t + p_{Y,t})$ (change in
net exports as a share of GDP, approximately).

The code is `dsge/model.py`; equation names there match the headings above.

## 4. Calibration (data only, inside the estimation window)

| Symbol | Meaning | Source |
| --- | --- | --- |
| $s_c, s_i, s_g, s_x, s_m$ | nominal shares of GDP | quarterly national accounts, window means |
| $\lambda$ | intermediate share of imports | Eurostat use table for imports (`FI_NAIO_USE_BP_IMP_A`), latest year published by the origin (three-year lag, as the BVAR's import weights) |
| $s_T$ | tradables' share of intermediate imports | same; tradables = NACE A, B, C |
| $\alpha_m, \alpha_N$ | imported inputs relative to output, tradable and non-tradable | same, with output (P1) from the total use table |
| $s_X$ | exports of A, B, C products relative to tradable output | same |
| $\omega_c$ | direct import share of private consumption | same |
| $w_k$ | final-demand import weights (consumption, government, investment, exports) | same |
| $\beta$ | discount factor $1/(1+\max(\bar r, 0))$ | window mean of the ECB rate minus consumption-deflator inflation |

Values: `dsge.calib.*` in results.json. With a negative mean real rate over the window
$\beta = 1$ (flagged).

## 5. Estimation

* Foreign block: AR(1)s by OLS on the demeaned foreign series, complete quarters only
  (block exogeneity: Finland does not affect it). Full covariance, so foreign shocks are
  correlated (literature review, synthesis point 2).
* Data at the origin come from the competition data layer without its edge filling:
  foreign quarters not complete by the origin's cut-off stay missing and the Kalman filter
  skips them (at 2026Q3 the four CPB-based series are missing for 2026Q3 itself).
* The other 30 parameters (11 trade, 8 domestic, 10 shock standard deviations, the GDP
  measurement error) are estimated jointly by Bayesian methods: Kalman-filter likelihood
  (`dsge/kalman.py`), approximate diffuse start for the six unit-root states, first four
  quarters left out of the likelihood, pandemic quarters 2020Q2-2020Q4 treated as missing
  for the domestic series (flagged: an alternative to the BVAR's pandemic scaling).
* Priors (`dsge/model.py`, PARAMS): weakly informative choices of this project, not taken
  from a paper (flagged): gamma for elasticities and speeds, beta for shares and
  persistences, inverse gamma for standard deviations. Bounds are sign restrictions.
* Posterior mode (Nelder-Mead then L-BFGS-B, twice), Hessian at the mode, random-walk
  Metropolis with the inverse Hessian as proposal (200000 draws, 50000 burn-in, every
  fiftieth kept, scale tuned for 20-40% acceptance). The draws are saved in
  `dsge/output/posterior_2026Q3.npz` with a fingerprint of code and data vintages.

## 6. The three cross-checks against the BVAR

1. **Equilibrium gaps.** For exports, export price, import price and imports, the
   distance from the long-run target (the bracket in each error-correction equation)
   at the end of the BVAR horizon, when the model is conditioned on the BVAR path,
   compared with the same gap's in-sample distribution. Imports have no adjustment lag
   (intermediate imports equal their target, final imports their target plus the
   import-preference state), so the import "gap" is (1 - lambda) times that state.
2. **Implied shocks.** The Kalman smoother is run over the sample plus the 13 BVAR
   quarters with only the four BVAR trade paths observed in the future. The smoothed
   shocks are the most likely shocks that make the DSGE reproduce the BVAR baseline
   (the method of "Incorporating judgement with DSGE models", screening.csv idx 216; literature review synthesis point 7).
   Standardised by their estimated standard deviation; the implausibility index is their
   mean square over all shocks and quarters. The like-for-like comparison value is the
   same index for in-sample smoothed shocks with only the four BVAR variables observed
   (unobserved directions shrink towards zero in both); the index with all series
   observed is also reported. A smooth median path needs small shocks by construction,
   so the check speaks to direction and pace, not to forecast uncertainty.
3. **Unconditional paths.** The DSGE mean forecast from the smoothed end-of-sample state,
   against the BVAR median, as cumulative change to 2029Q4.

## 7. Scenarios

A scenario is a deviation from whatever baseline is used (the BVAR baseline here):
because the model is linear, the deviation does not depend on the baseline. Foreign
scenarios fix the paths of all six foreign variables: the named one moves, the other five
stay at baseline (ceteris paribus external assumptions); each quarter the foreign shocks
are set so the paths hold, unanticipated (as in conditional forecasting). The wage
scenario is a one-off wage shock sized to raise wages 1% on impact.

Each scenario reports, for exports, imports, their prices, the terms of trade, GDP
(100 x log deviation, close to percent at these sizes) and net exports (percentage points
of GDP): next quarter; average of quarters
1-4; average of quarters 5-8; the last quarter (2029Q4); and the sum over the 13
quarters. Bands: 10th and 90th percentiles over 200 posterior draws.
Scenario sizes given in percent enter as exact log changes, log(1 + x/100).

Two variants hold only one foreign variable (energy, the euro) and let the other five
move as they typically do with it: the most likely (minimum-norm) foreign innovations
that deliver the path, so correlations in the foreign block carry over.

Add a scenario in `scenarios()` of `dsge/report_2026Q3.py`, or call
`dsge.analysis.run_scenario` with any paths for any variables and as many shocks to hold
them.

## 8. Running it

```
python dsge/estimate_2026Q3.py     # posterior: about half an hour on one core
python dsge/report_2026Q3.py       # tables, figures, results dsge.* (about a minute)
pytest tests/test_dsge.py -q        # solver, filter, identities, homogeneity, no leakage
python dsge/literature/search.py    # re-runs the literature search (network)
```

A new origin: copy both scripts with a new ORIGIN (the data layer cuts everything at the
origin's information set).

## 9. Departures from the proposal (flagged for Tatu)

* Shock standard deviations have inverse-gamma priors with the stated mean and sd, cut at
  an upper bound of 0.5; the cut removes part of the heavy tail, so the effective prior sd
  is below the stated one. The stated values are what results.json records.
* 16 shocks, not 13: each observed series needs a shock (or measurement error) to avoid
  stochastic singularity, and the foreign block has six observed series.
* 30 estimated parameters, not about 12: the domestic block's 8 parameters and the shock
  standard deviations are estimated too, because calibrating them would have meant
  taking numbers from papers without a saved source. 11 of the 30 are trade parameters.
* Export pricing: the proposal's pure Calvo curves could not match the quarterly
  co-movement of Finnish trade deflators with foreign prices (estimated adjustment was
  near zero in a first version, which is not kept); the hybrid curve adds short-run
  pass-through $\phi$. The P1 pass-through ECM is its backward-looking special case
  (forward term off).
* Foreign block: AR(1)s with correlated innovations instead of a full VAR(1) (see
  section 3).
* Employment is not modelled; wages error-correct to productivity and the GDP deflator.
* The DSGE is not a registered forecast competitor (D10).
