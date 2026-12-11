"""Known-answer tests: inputs with an analytic answer worked out by hand.

Each test states the closed form it checks. Synthetic numbers only.
"""
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from datalayer import transforms  # noqa: E402
from features.pipeline import apply as feature_apply  # noqa: E402
from forecasting import metrics, models  # noqa: E402
from mathcheck import normal_quantile_ratio, quarterly, random_walk_log  # noqa: E402

H = 8


def _periods(y, h=H):
    return pd.period_range(y.index[-1] + 1, periods=h, freq="Q")


# ---- naive: ARIMA(0,1,0) on logs -----------------------------------------------------

def test_naive_point_is_last_value_at_every_horizon():
    # E[log y_{n+h} | y_1..n] = log y_n for a random walk, and exp(log y_n) = y_n.
    y = quarterly(np.exp(random_walk_log(60)))
    f = models.forecast(y, _periods(y), ("naive",))["naive"]
    np.testing.assert_allclose(f["point"], y.iloc[-1], rtol=1e-12)


def test_naive_interval_widens_with_sqrt_h_and_gaussian_quantiles():
    # Var(log y_{n+h} - log y_n) = h sigma^2, so the log half-width is z * sigma * sqrt(h):
    # half(h) / half(1) = sqrt(h), and half95 / half80 = z_.975 / z_.90.
    y = quarterly(np.exp(random_walk_log(60)))
    f = models.forecast(y, _periods(y), ("naive",))["naive"]
    half80 = np.log(f["hi80"] / f["point"]).to_numpy()
    half95 = np.log(f["hi95"] / f["point"]).to_numpy()
    h = np.arange(1, H + 1)
    np.testing.assert_allclose(half80 / half80[0], np.sqrt(h), rtol=1e-6)
    np.testing.assert_allclose(half95 / half80, normal_quantile_ratio(), rtol=1e-6)
    # symmetric in logs: point is the geometric midpoint of each interval
    np.testing.assert_allclose(np.log(f["lo80"] * f["hi80"]) / 2, np.log(f["point"]), rtol=1e-10)


def test_naive_ignores_all_history_but_the_last_value():
    y1 = quarterly(np.exp(random_walk_log(60, seed=1)))
    y2 = quarterly(np.exp(random_walk_log(60, seed=2)))
    y2.iloc[-1] = y1.iloc[-1]
    p1 = models.forecast(y1, _periods(y1), ("naive",))["naive"]["point"]
    p2 = models.forecast(y2, _periods(y2), ("naive",))["naive"]["point"]
    np.testing.assert_allclose(p1, p2, rtol=1e-12)


# ---- drift: ARIMA(0,1,0) + constant on logs ------------------------------------------

def test_drift_point_is_last_value_plus_h_times_mean_growth():
    # The Gaussian MLE of the drift in a random walk with drift is the mean difference
    # c = (log y_n - log y_1) / (n - 1); the forecast is log y_n + h c.
    logy = random_walk_log(120, drift=0.01)
    y = quarterly(np.exp(logy))
    f = models.forecast(y, _periods(y), ("drift",))["drift"]
    c = (logy[-1] - logy[0]) / (len(logy) - 1)
    expected = logy[-1] + c * np.arange(1, H + 1)
    # The state-space MLE and the closed form differ only by optimiser error. Tolerance:
    # 5% of the drift's sampling SE (sigma / sqrt(n) ~ 2e-3), i.e. 1e-4 in log points, so
    # any estimator error that matters statistically fails the test.
    sigma, n = 0.02, len(logy) - 1
    np.testing.assert_allclose(np.log(f["point"]), expected, atol=0.05 * sigma / np.sqrt(n))


def test_drift_on_exact_geometric_growth_extrapolates_the_line():
    # log y_t = a + b t with tiny noise: forecast log y_{n+h} = a + b (n + h).
    n, a, b = 80, 4.0, 0.012
    t = np.arange(n)
    logy = a + b * t + 1e-6 * np.sin(t)
    y = quarterly(np.exp(logy))
    f = models.forecast(y, _periods(y), ("drift",))["drift"]
    np.testing.assert_allclose(np.log(f["point"]), a + b * (n - 1 + np.arange(1, H + 1)),
                               atol=1e-4)


# ---- ARIMA forecast recursions given the fitted parameters ---------------------------

def test_arima111_forecast_follows_its_recursion():
    # For d_t = Delta log y_t: (d_t - mu) = phi (d_{t-1} - mu) + e_t + theta e_{t-1}.
    # Beyond one step, E[d_{n+h}] - mu = phi^(h-1) (E[d_{n+1}] - mu), and the level
    # forecast is the cumulative sum of the difference forecasts.
    logy = random_walk_log(150, drift=0.008)
    res = models._arima(logy, (1, 1, 1), "t", H)
    names = list(res.param_names)
    mu, phi = res.params[names.index("x1")], res.params[names.index("ar.L1")]
    path = np.asarray(res.get_forecast(H).predicted_mean)
    d = np.diff(np.concatenate([[logy[-1]], path]))
    np.testing.assert_allclose(d[1:] - mu, phi ** np.arange(1, H) * (d[0] - mu), atol=1e-10)


# ---- metrics ---------------------------------------------------------------------------

def test_mase_scale_is_mean_absolute_first_difference():
    # |3-1|, |2-3|, |6-2| -> (2 + 1 + 4) / 3
    assert models.mase_scale(quarterly([1, 3, 2, 6])) == pytest.approx(7 / 3)


@pytest.mark.parametrize("y, expected", [
    (5.0, 4.0),                       # inside [3, 7]: width only
    (3.0, 4.0),                       # on the boundary counts as inside
    (1.0, 4.0 + (2 / 0.2) * 2.0),     # below: width + (2/alpha)(lo - y)
    (10.0, 4.0 + (2 / 0.2) * 3.0),    # above: width + (2/alpha)(y - hi)
])
def test_winkler_hand_cases(y, expected):
    assert metrics.winkler(3.0, 7.0, y, 0.2) == pytest.approx(expected)


def test_dm_statistic_matches_hand_formula_h1():
    # h = 1: d_t = e1^2 - e2^2, V = gamma_0 / n, DM = dbar / sqrt(V);
    # HLN factor sqrt((n + 1 - 2h + h(h-1)/n) / n) = sqrt((n - 1) / n); t_{n-1} reference.
    e1 = np.array([1.0, -2.0, 1.5, 0.5, -1.0, 2.0, -0.5, 1.0, 1.2, -0.8])
    e2 = np.array([0.5, -1.0, 1.0, 0.2, -0.4, 1.0, -0.3, 0.6, 0.5, -0.2])
    d = e1 ** 2 - e2 ** 2
    n = len(d)
    stat = d.mean() / math.sqrt(np.mean((d - d.mean()) ** 2) / n) * math.sqrt((n - 1) / n)
    assert metrics.dm_test(e1, e2, 1) == pytest.approx(2 * stats.t.sf(abs(stat), n - 1))


@pytest.mark.xfail(strict=True, reason="dm_test divides gamma_k by n - k; "
                   "docs/forecast-methods.md section 7 specifies 1/n. Reported to Tatu "
                   "2026-12-11; fixing it changes recorded h > 1 p-values.")
def test_dm_statistic_matches_documented_formula_h2():
    # docs/forecast-methods.md: gamma_k = (1/n) sum (d_o - dbar)(d_{o-k} - dbar),
    # V = (gamma_0 + 2 gamma_1) / n for h = 2, HLN factor with h = 2, t_{n-1}.
    e1 = np.array([1.0, -2.0, 1.5, 0.5, -1.0, 2.0, -0.5, 1.0, 1.2, -0.8, 0.3, 1.7])
    e2 = np.array([0.5, -1.0, 1.0, 0.2, -0.4, 1.0, -0.3, 0.6, 0.5, -0.2, 0.9, 0.1])
    d = e1 ** 2 - e2 ** 2
    n, h, dc = len(d), 2, d - d.mean()
    g0, g1 = np.sum(dc * dc) / n, np.sum(dc[1:] * dc[:-1]) / n
    stat = d.mean() / math.sqrt((g0 + 2 * g1) / n)
    stat *= math.sqrt((n + 1 - 2 * h + h * (h - 1) / n) / n)
    assert metrics.dm_test(e1, e2, h) == pytest.approx(2 * stats.t.sf(abs(stat), n - 1),
                                                       rel=1e-9)


def test_dm_too_few_pairs_or_zero_variance_is_nan():
    e = np.ones(20)
    assert math.isnan(metrics.dm_test(e[:5], e[:5] * 2, 1))   # n < 8
    assert math.isnan(metrics.dm_test(e, e, 1))               # d == 0, variance 0


def test_dm_zero_variance_threshold_is_rounding_level_only():
    # Constant d: undefined (NaN) at any scale. d with a tiny but real spread (1e-6
    # relative): defined, and with mean far from zero, overwhelmingly significant.
    n = 30
    for c in (1e-3, 0.1, 1.0, 1e3):
        assert math.isnan(metrics.dm_test(np.zeros(n), c * np.ones(n), 1))
    e2 = np.ones(n) + 1e-6 * np.sin(np.arange(n))
    p = metrics.dm_test(np.zeros(n), e2, 1)
    assert not math.isnan(p) and p < 1e-10


def test_summarise_coverage_mase_and_relative_rmse_by_hand():
    rows = []
    for o, (act, pn, pm) in enumerate([(10.0, 8.0, 9.0), (12.0, 11.0, 12.5),
                                       (11.0, 13.0, 11.0), (9.0, 9.0, 10.0)]):
        for m, p in (("naive", pn), ("m", pm)):
            rows.append({"target": "t", "model": m, "horizon": 1, "origin_period": str(o),
                         "point": p, "lo80": p - 1, "hi80": p + 1, "lo95": p - 2,
                         "hi95": p + 2, "actual": act, "scale": 2.0})
    s = metrics.summarise(pd.DataFrame(rows)).set_index("model")
    # m errors: 1, -0.5, 0, -1 ; naive errors: 2, 1, -2, 0
    assert s.loc["m", "mase"] == pytest.approx((1 + 0.5 + 0 + 1) / 4 / 2)
    assert s.loc["m", "cov80"] == pytest.approx(1.0)
    assert s.loc["naive", "cov80"] == pytest.approx(0.5)
    rm, rn = math.sqrt((1 + 0.25 + 0 + 1) / 4), math.sqrt((4 + 1 + 4 + 0) / 4)
    assert s.loc["m", "rel_rmse_vs_naive"] == pytest.approx(rm / rn)
    assert s.loc["naive", "rel_rmse_vs_naive"] == pytest.approx(1.0)


# ---- transforms and feature steps -----------------------------------------------------

def _frame(values, start="2020Q1"):
    p = pd.period_range(start, periods=len(values), freq="Q").astype(str)
    return pd.DataFrame({"period": p, "value": values})


def test_yoy_pct_and_diff_by_hand():
    df = _frame([100.0, 101.0, 102.0, 103.0, 110.0])
    assert transforms.apply("yoy_pct", df, "2021Q1", "Q") == pytest.approx(10.0)
    assert transforms.apply("diff", df, "2021Q1", "Q") == pytest.approx(7.0)
    assert transforms.apply("level", df, "2020Q3", "Q") == 102.0


def test_log_diff_of_geometric_growth_is_the_growth_rate():
    # y_t = y_0 (1 + g)^t  =>  Delta log y_t = log(1 + g), yoy = ((1 + g)^4 - 1) * 100
    g = 0.01
    y = quarterly(100 * (1 + g) ** np.arange(20))
    np.testing.assert_allclose(feature_apply(y, ["log", "diff"]).dropna(), math.log1p(g))
    np.testing.assert_allclose(feature_apply(y, ["yoy"]).dropna(), ((1 + g) ** 4 - 1) * 100)


def test_seasonal_difference_removes_a_fixed_quarterly_pattern():
    pattern = np.array([3.0, -1.0, -4.0, 2.0])
    y = quarterly(10 + 0.5 * np.arange(24) + np.tile(pattern, 6))
    # (a + b t + s_t) - (a + b (t-4) + s_{t-4}) = 4 b
    np.testing.assert_allclose(feature_apply(y, ["sdiff"]).dropna(), 4 * 0.5)
