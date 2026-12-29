# Finland DSGE: model, math and how to run it

An estimated dynamic stochastic general equilibrium (DSGE) model of Finland as a small
member of the euro area. It is built on the design of a hand-calibrated script by the
model's owner and keeps its core: the ECB rate, the euro and world demand are given from
outside; some households live hand to mouth; prices react to slack, so a weak economy
becomes more competitive and recovers. It adds import volumes, export and import prices,
sticky import and retail prices (gradual euro pass-through), wages, hours, investment,
capital and foreign debt, and it is estimated on Finnish data.

Unlike `dsge/` (a semi-structural trade model), households, firms, unions and importers
here optimise, and the economy has a supply side. Results: the note
`notes/2026-12-22-finland-dsge.md`; figures `findsge.*` in `results/results.json`.

## 1. Notation

Lower-case letters are log deviations from trend. Each observed series has its own
deterministic drift (its in-window mean growth). $\Delta z_t = z_t - z_{t-1}$, $E_t$ is
the model-consistent expectation, $\kappa(\xi) = (1-\xi)(1-\beta\xi)/\xi$ is the slope of
a Calvo price curve when a share $\xi$ of prices is not reset in a quarter.

Unit roots: world demand, three foreign price levels, the exchange rate and productivity
are permanent. All other variables return to long-run relations with them.

## 2. Equations (names match `findsge/model.py`)

**Abroad** (AR(1) growth rates with correlated innovations, by OLS; $i$ in level). Foreign
prices are in the partners' own currencies; $s$ is Finland's nominal effective exchange
rate, up = weaker euro.

$$p_{cx} = p^f_{cx} + s,\qquad p_{mx} = p^f_{mx} + s,\qquad p_e = p^f_e + s$$

**Households.** Optimisers have log utility with external habit $h$ and can borrow abroad;
the interest rate they face falls with net foreign assets $b$, which makes the long run
well defined although the ECB rate does not respond to Finland.

$$r_t = i_t - \psi b_t - E_t\Delta p_{c,t+1}$$

$$c^o_t = \tfrac{h}{1+h}c^o_{t-1} + \tfrac{1}{1+h}E_t c^o_{t+1} - \tfrac{1-h}{1+h}r_t + z^c_t,\qquad c^r_t = w_t + n_t - p_{c,t}$$

$$c_t = (1-s_r)c^o_t + s_r c^r_t$$

**Wages** (Calvo, indexed to past consumer prices; $\varepsilon_w$ labour demand elasticity)

$$\Delta w_t - \iota_w\Delta p_{c,t-1} = \beta E_t(\Delta w_{t+1} - \iota_w\Delta p_{c,t}) + \tfrac{\kappa(\xi_w)}{1+\varphi\varepsilon_w}\Big[p_{c,t} + \varphi n_t + \tfrac{c_t - hc_{t-1}}{1-h} - w_t\Big] + \varepsilon^w_t$$

**Investment and capital** ($q^k$ value of capital, $r^k$ real rental rate)

$$inv_t = \tfrac{1}{1+\beta}inv_{t-1} + \tfrac{\beta}{1+\beta}E_t inv_{t+1} + \tfrac{1}{(1+\beta)S}\big[q^k_t - (p_{i,t} - p_{c,t})\big] + z^i_t$$

$$q^k_t = -r_t + [1-\beta(1-\delta)]E_t r^k_{t+1} + \beta(1-\delta)E_t q^k_{t+1},\qquad k_t = (1-\delta)k_{t-1} + \delta\, inv_t$$

**Domestic firms** ($a$ permanent productivity with autocorrelated growth)

$$y^H_t = \alpha k_{t-1} + (1-\alpha)(n_t + a_t),\qquad r^k_t + p_{c,t} + k_{t-1} = w_t + n_t$$

$$mc_t = \alpha(r^k_t + p_{c,t}) + (1-\alpha)(w_t - a_t)$$

$$\Delta p_{H,t} - \iota_p\Delta p_{H,t-1} = \beta E_t(\Delta p_{H,t+1} - \iota_p\Delta p_{H,t}) + \kappa(\xi_p)(mc_t - p_{H,t}) + \varepsilon^p_t$$

**Final goods.** Each use $f \in \{c, i, g, x\}$ combines domestic value added and imports
with total import content $\mu_f$. Buyers react to the relative price with a lag.

$$p_f = (1-\mu_f)p_H + \mu_f p_m\quad(f = i, g, x),\qquad p_c = (1-\mu_c)p_H + (\mu_c - w_e)p_{mr} + w_e p_{en}$$

$$g^r_t = \rho_{qm} g^r_{t-1} + (1-\rho_{qm})(p_{m,t} - p_{H,t})$$

$$m_t = \sum_f \tfrac{s_f\mu_f}{s_m}\big[f_t + (1-\mu_f)(z^m_t - \sigma_m g^r_t)\big],\qquad y^H_t = \sum_f s_f(1-\mu_f)\big[f_t - \mu_f(z^m_t - \sigma_m g^r_t)\big]$$

The two add up: $y_t = \sum_f s_f f_t - s_m m_t = y^H_t$ (tested for every shock).

**Consumer energy.** Households buy fuel directly. Its price follows the world energy price
with a lag and enters consumer prices with the fuel share $w_e$ of household consumption.

$$p_{en,t} = \rho_e p_{en,t-1} + (1-\rho_e)p_{e,t}$$

**Import prices.** Energy and a share $\phi_m$ of other imports follow the world price at
once; the rest is reset à la Calvo. Other imported consumer goods reach shops at a sticky
retail price $p_{mr}$.

$$p_m = \theta_e p_e + (1-\theta_e)[\phi_m p_{mx} + (1-\phi_m)p_{ms}],\qquad \Delta p_{ms,t} = \beta E_t\Delta p_{ms,t+1} + \kappa(\xi_m)(p_{mx,t} - p_{ms,t}) + \varepsilon^{pm}_t$$

$$\Delta p_{mr,t} = \beta E_t\Delta p_{mr,t+1} + \kappa(\xi_r)[\phi_m p_{mx,t} + (1-\phi_m)p_{ms,t} - p_{mr,t}]$$

**Exports.** A share $\phi_x$ is priced at competitors' prices; the rest is sticky around
own cost $p_x^{mc} = (1-\mu_x)p_H + \mu_x p_m$.

$$p_x = \phi_x p_{cx} + (1-\phi_x)p_{xs},\qquad \Delta p_{xs,t} = \beta E_t\Delta p_{xs,t+1} + \kappa(\xi_x)(p^{mc}_{x,t} - p_{xs,t}) + \varepsilon^{px}_t$$

$$x_t = y^*_t + \eta_x q^g_t + z^x_t,\qquad q^g_t = \rho_{qx}q^g_{t-1} + (1-\rho_{qx})(p_{cx,t} - p_{x,t})$$

**Government, foreign assets**

$$g_t = \rho_g g_{t-1} + (1-\rho_g)a_t + \varepsilon^g_t,\qquad b_t = \beta^{-1}b_{t-1} + nx_t$$

$$nx_t = s_x(x_t + p_{x,t}) - s_m(m_t + p_{m,t}) - (s_x - s_m)(y_t + p_{Y,t})$$

**What the statistics show.** Published quarterly volumes of exports, imports, investment,
government consumption and hours equal the model variable plus timing noise in the level (a
ship delivered a month later moves exports and inventories, not production). Published GDP
is $y$ plus a stationary term $z^d$ for inventories and the statistical discrepancy.

## 3. Fixed numbers

| Symbol | Source |
| --- | --- |
| $\beta, \delta, \psi, \varepsilon_w$ | Bank of Finland, Aino 2.0 (DP 16/2016), table 2; `FIXED` in `model.py` |
| $s_f, s_m$ | national accounts, in-window means of nominal shares, inventories excluded |
| $\mu_f$ | Eurostat input-output tables (industry by industry), Leontief inverse, latest table published by the origin; one factor scales them to the import share of GDP |
| $w_e$ | refined petroleum products as a share of household consumption at basic prices (before taxes and trade margins), Eurostat use table of the same year |
| $\alpha$ | one minus the in-window labour share (self-employed at the average wage) |

## 4. Estimation

* 17 quarterly series from 2000Q1 (list: `findsge/data.py`), growth rates minus in-window
  means; the three worst pandemic quarters are missing for the domestic series.
* Kalman-filter likelihood; the initial state is 128 years of shocks from the steady
  state; first four quarters left out.
* Priors: `PARAMS` in `model.py`. Where a parameter is also in Aino 2.0 its *prior* is
  used (stickiness, price indexation, habit, investment cost, export elasticity). Aino's
  *estimates* are not used as priors, because they come from overlapping Finnish data and
  would count it twice; they are a comparison instead.
* Mode by L-BFGS-B (in the backtest from two starting points, because some origins have
  two modes), then four Metropolis chains from dispersed starts. A pilot run
  learns the proposal covariance. Reported: split R-hat and effective number of draws.

## 5. Choices made while building (for review)

1. The rate on foreign debt depends on net foreign assets. Without it a rational household
   under a given ECB rate has no unique path.
2. Hand-to-mouth households consume labour income. In the original script consumption
   follows GDP and an energy term `a_tot`; here dearer imports cut real income directly.
3. Export and import volumes carry timing noise. Without it the gap between GDP and its
   components had to be absorbed by an implausibly large GDP measurement error.
4. A version with a free weight on competitors in the sticky export price fitted about
   equally well; the standard constant-markup version is used.
5. The long-run import elasticity is barely identified: a low elasticity with a quick
   reaction and one near Aino's with a slow reaction fit the same. The prior is centred
   on Aino's elasticity between domestic and imported consumer inputs.
6. A sticky retail price for imported consumer goods improved the fit clearly.
7. Taxes, transfers, public employment, housing, banks and variable capacity use are left
   out. Steady-state growth enters only through the drifts.
8. Foreign demand has one-to-one effects on exports, and foreign variables do not react to
   Finland.
9. The backtest starts at 2013Q1, one quarter after the BVAR's, because no input-output
   table was published before that.
10. Backtest forecasts use parameter draws from a normal approximation around the mode at each
   origin; the forecast from the latest quarter uses the full posterior. Trend growth rates and the
   foreign block stay at their estimates, so the bands leave out uncertainty about them.
11. At the three pandemic origins the forecast starts from the published level, although
   that quarter's growth is missing in estimation. The slump is therefore carried forward
   as if permanent.

12. Scenarios are sequences of unanticipated shocks: each quarter people expect the foreign
   variables to follow their estimated dynamics, not the imposed path. The ECB rate is very
   persistent in those dynamics, so a rise that fades faster keeps surprising people and
   its effect is larger than that of a rise known to be temporary.

13. Consumer energy prices (owner's decision, 2026-12-29). Before, fuel went through the same
   sticky retail price as other imported goods, and energy barely moved consumer prices. The
   weight is calibrated, the speed estimated. Passing energy on at once fitted clearly worse.
14. The BVAR comparison uses the competition's information set, which leaves out the last
   quarter of world trade data at each origin. `quarterly_dsge/` uses fixed publication delays.

`findsge/sensitivity.py` re-estimates the model with the export, import and labour supply
elasticities fixed low and high, and with real rigidity in prices and wages.

These comparisons (3-6) were made on the full sample to 2026Q3, so the backtest is not a
blind test of the model's structure, only of its forecasts given that structure.

## 6. Running it

```
python findsge/estimate_origin.py   # posterior at 2026Q3 (--origin for another), over an hour on four cores
python findsge/backtest.py          # 54 origins, under an hour on four cores
python findsge/sensitivity.py       # fixed elasticities and real rigidity, about ten minutes
python findsge/report.py            # tables, figures, results findsge.*
python findsge/write_note.py        # the note, from results.json
pytest tests/test_findsge.py tests/test_quarterly_dsge.py -q
```

Each saved file carries a fingerprint of code, settings, package versions and data; the
report refuses stale ones. For a new quarter, use the self-contained folder
`quarterly_dsge/`, which downloads its own data. Its copies of `dataset.py`, `model.py`,
`estimate.py` and `analysis.py` must equal the ones here (tested): copy them after a change.
