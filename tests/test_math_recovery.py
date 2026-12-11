"""Simulation tests: data generated with known parameters.

Estimators must recover the parameters within a few theoretical standard errors, and
interval coverage and test size must match their nominal rates within a binomial band.
All draws are seeded, so a pass or a failure is reproducible. Marked `slow`
(`pytest -m "not slow"` skips them locally; CI runs them).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from forecasting import metrics, models  # noqa: E402
from mathcheck import SEED, arma_diffs, binomial_band, quarterly, random_walk_log  # noqa: E402

pytestmark = pytest.mark.slow
Z = 4.0  # tolerance in standard errors


def _params(res):
    return dict(zip(res.param_names, np.asarray(res.params)))


def test_drift_model_recovers_drift_and_variance():
    # Random walk with drift mu, shock sd sigma, n steps: SE(mu_hat) = sigma / sqrt(n),
    # SE(sigma2_hat) ~ sigma^2 sqrt(2 / n).
    n, mu, sigma = 400, 0.01, 0.02
    p = _params(models._arima(random_walk_log(n + 1, mu, sigma), (0, 1, 0), "t", 1))
    assert abs(p["x1"] - mu) < Z * sigma / np.sqrt(n)
    assert abs(p["sigma2"] - sigma ** 2) < Z * sigma ** 2 * np.sqrt(2 / n)


@pytest.mark.parametrize("phi", [-0.5, 0.3, 0.7])
def test_arima110_recovers_ar_coefficient(phi):
    # Asymptotic SE of the AR(1) MLE: sqrt((1 - phi^2) / n).
    n, mu = 400, 0.005
    logy = 4 + np.cumsum(arma_diffs(n, phi=phi, mu=mu, seed=SEED + int(10 * phi)))
    p = _params(models._arima(logy, (1, 1, 0), "t", 1))
    assert abs(p["ar.L1"] - phi) < Z * np.sqrt((1 - phi ** 2) / n)
    assert abs(p["x1"] - mu) < Z * 0.02 / (1 - phi) / np.sqrt(n)


def test_arima111_recovers_ar_and_ma_coefficients():
    # ARMA(1,1) asymptotic covariance (Box-Jenkins): with phi, theta,
    # Var(phi_hat) = (1 - phi^2)(1 + phi theta)^2 / ((phi + theta)^2 n),
    # Var(theta_hat) = (1 - theta^2)(1 + phi theta)^2 / ((phi + theta)^2 n).
    n, phi, theta = 600, 0.6, 0.3
    logy = 4 + np.cumsum(arma_diffs(n, phi=phi, theta=theta, mu=0.004))
    p = _params(models._arima(logy, (1, 1, 1), "t", 1))
    k = (1 + phi * theta) ** 2 / ((phi + theta) ** 2 * n)
    assert abs(p["ar.L1"] - phi) < Z * np.sqrt((1 - phi ** 2) * k)
    assert abs(p["ma.L1"] - theta) < Z * np.sqrt((1 - theta ** 2) * k)


@pytest.mark.parametrize("model", ["naive", "drift"])
def test_interval_coverage_matches_nominal_under_the_true_model(model):
    # Simulate R paths from the model's own DGP, forecast h = 1 and 4 from each, and
    # count how often the 80% and 95% intervals contain the realised value. Parameter
    # estimation makes finite-sample coverage slightly below nominal, well within band.
    reps, n, horizons = 500, 80, (1, 4)
    drift = 0.01 if model == "drift" else 0.0
    hits = {(h, lv): 0 for h in horizons for lv in (80, 95)}
    for r in range(reps):
        logy = random_walk_log(n + max(horizons), drift, 0.02, seed=SEED + r)
        y = quarterly(np.exp(logy))
        train, future = y.iloc[:n], y.iloc[n:]
        f = models.forecast(train, future.index, (model,))[model]
        for h in horizons:
            v = future.iloc[h - 1]
            for lv in (80, 95):
                hits[(h, lv)] += f[f"lo{lv}"].iloc[h - 1] <= v <= f[f"hi{lv}"].iloc[h - 1]
    for (h, lv), k in hits.items():
        # z = 3.5 with 500 reps: +/- 6 points at 80%, so a 70% interval labelled 80% fails
        lo, hi = binomial_band(lv / 100, reps, z=3.5)
        assert lo <= k / reps <= hi, (model, h, lv, k / reps)


def test_dm_test_has_nominal_size_under_the_null():
    # Two forecasts with independent N(0,1) errors: equal expected loss, so the 5% test
    # should reject in about 5% of samples.
    reps, n = 1000, 40
    g = np.random.default_rng(SEED)
    rej = sum(metrics.dm_test(g.normal(size=n), g.normal(size=n), 1) < 0.05
              for _ in range(reps))
    lo, hi = binomial_band(0.05, reps)
    assert lo <= rej / reps <= hi


def test_dm_test_has_its_theoretical_power_when_one_forecast_is_worse():
    # e1 ~ N(0,1), e2 = 2u, u ~ N(0,1): d = e1^2 - 4u^2 has mean -3 and variance
    # Var(e1^2) + 16 Var(u^2) = 2 + 32 = 34. With the HLN factor the statistic is close to
    # a noncentral t_{n-1} with noncentrality 3 / sqrt(34) * sqrt(n) * sqrt((n-1)/n);
    # power = P(|T| > t_crit). The rejection rate must reach that within a binomial band.
    reps, n = 400, 40
    nc = 3 / np.sqrt(34) * np.sqrt(n) * np.sqrt((n - 1) / n)
    crit = stats.t.ppf(0.975, n - 1)
    power = stats.nct.sf(crit, n - 1, nc) + stats.nct.cdf(-crit, n - 1, nc)
    g = np.random.default_rng(SEED)
    rej = sum(metrics.dm_test(g.normal(size=n), 2 * g.normal(size=n), 1) < 0.05
              for _ in range(reps))
    lo, _ = binomial_band(power, reps)
    assert rej / reps >= lo, (rej / reps, power)


def test_mase_scale_estimates_expected_absolute_step():
    # For a Gaussian random walk without drift, E|Delta y| = sigma sqrt(2 / pi) in logs;
    # in levels near exp(4) with small steps, the scale is ~ exp(4) * sigma sqrt(2/pi).
    n, sigma = 2000, 0.001
    y = pd.Series(np.exp(random_walk_log(n, 0.0, sigma)))
    expected = float(y.mean()) * sigma * np.sqrt(2 / np.pi)
    assert models.mase_scale(y) == pytest.approx(expected, rel=0.05)
