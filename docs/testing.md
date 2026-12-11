# Math-based tests

`pytest tests/ -x -q` runs everything; `pytest -m "not slow"` skips the Monte Carlo
tests (about 15 s). All test data are synthetic and seeded (`tests/mathcheck.py`), and `hypothesis` runs
derandomized (`tests/conftest.py`), so a failure reproduces exactly.

| File | Kind | What it checks |
|---|---|---|
| `tests/test_math_known_answers.py` | known answer | closed forms: naive = last value, log interval width grows with the square root of h, drift = mean growth, ARIMA(1,1,1) forecast recursion, MASE scale, Winkler, Diebold-Mariano, transforms and feature steps |
| `tests/test_math_properties.py` | property / invariance | `hypothesis`-generated inputs: Winkler bounds, MASE scale equivariance, DM symmetry and scale invariance, ensemble order-free and bounded; every model's forecast scales with the series' units; intervals do not shrink with horizon |
| `tests/test_math_recovery.py` | simulation (`slow`) | data with known parameters: drift, AR and ARMA coefficients recovered within 4 standard errors; 80% and 95% interval coverage and DM test size at nominal rates within a binomial band |
| `tests/test_leakage.py` | leakage | garbage after the origin must not move anything computed at the origin: feature steps, and every model, the ensemble and the MASE scale through the real backtest loop |

## Adding tests for new code

- New model: add it to the scale-equivariance and interval-width grids in
  `test_math_properties.py`, simulate from its own data-generating process in
  `test_math_recovery.py` and check that its parameters and coverage come back.
- Anything fitted to data (scalers, standardisation, rolling windows, combination
  weights): add a case to `test_leakage.py` with `mathcheck.assert_no_lookahead`.
- Tolerances come from theory (standard errors, binomial bands), not from what the
  current code happens to produce. A test was shown to fail when the 80% interval is
  mis-labelled (a 70% interval breaks the coverage test).
