"""Known-answer and recovery tests for round two's estimators (docs/testing.md):
quantile regression forest weights, the sparse-group lasso solver and its lambda_max, the
macroeconomic random forest tree, and the Legendre lag basis."""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
pytest.importorskip("sklearn")

from forecasting.competition.round2 import (_ridge, legendre_basis, mrf_tree, qrf_quantiles,  # noqa: E402
                                            sgl_fit, sgl_lambda_max)


def test_qrf_single_leaf_gives_empirical_quantiles():
    from sklearn.ensemble import RandomForestRegressor
    rng = np.random.default_rng(0)
    X = rng.normal(size=(101, 3)); y = rng.normal(size=101)
    f = RandomForestRegressor(n_estimators=3, min_samples_leaf=101, bootstrap=False, random_state=0).fit(X, y)
    q = qrf_quantiles(f, X, y, X[:2], (0.1, 0.5, 0.9))
    ys = np.sort(y)
    want = [ys[int(np.ceil(p * 101)) - 1] for p in (0.1, 0.5, 0.9)]
    np.testing.assert_allclose(q[0], want); np.testing.assert_allclose(q[1], want)


def test_qrf_recovers_conditional_quantiles():
    from sklearn.ensemble import RandomForestRegressor
    rng = np.random.default_rng(1)
    x = rng.uniform(0, 1, size=4000); y = np.where(x > 0.5, 10.0, 0.0) + rng.normal(size=4000)
    f = RandomForestRegressor(n_estimators=50, min_samples_leaf=50, random_state=0).fit(x[:, None], y)
    q = qrf_quantiles(f, x[:, None], y, np.array([[0.25], [0.75]]))
    np.testing.assert_allclose(q[:, 1], [0.0, 10.0], atol=0.25)               # medians
    np.testing.assert_allclose(q[:, 2] - q[:, 0], 2 * 1.2816, atol=0.4)       # N(0,1) 10-90 range


def test_sgl_with_alpha_one_is_the_lasso():
    from sklearn.linear_model import Lasso
    rng = np.random.default_rng(2)
    Z = rng.normal(size=(200, 6)); y = Z @ np.array([1.0, 0, 0, -2, 0, 0.5]) + rng.normal(size=200) * 0.1
    b = sgl_fit(Z, y, gsize=1, lam=0.05, alpha=1.0, n_unpen=0, iters=20000, tol=1e-12)
    ref = Lasso(alpha=0.05, fit_intercept=False, tol=1e-12, max_iter=100000).fit(Z, y).coef_
    np.testing.assert_allclose(b, ref, atol=1e-6)


def test_sgl_zero_penalty_is_least_squares():
    rng = np.random.default_rng(3)
    Z = np.column_stack([np.ones(150), rng.normal(size=(150, 8))]); y = rng.normal(size=150)
    b = sgl_fit(Z, y, gsize=4, lam=0.0, alpha=0.5, n_unpen=1, iters=50000, tol=1e-13)
    np.testing.assert_allclose(b, np.linalg.lstsq(Z, y, rcond=None)[0], atol=1e-6)


def test_sgl_lambda_max_is_the_zero_boundary():
    rng = np.random.default_rng(4)
    Z = np.column_stack([np.ones(300), rng.normal(size=(300, 13))])
    y = Z[:, 5] - Z[:, 9] + rng.normal(size=300)
    lm = sgl_lambda_max(Z, y, gsize=4, alpha=0.5, n_unpen=2)
    at = sgl_fit(Z, y, 4, lm * 1.001, 0.5, 2, iters=20000, tol=1e-12)
    below = sgl_fit(Z, y, 4, lm * 0.9, 0.5, 2, iters=20000, tol=1e-12)
    assert np.all(at[2:] == 0) and np.any(below[2:] != 0)


def test_mrf_tree_without_split_is_ridge_and_recovers_a_break():
    rng = np.random.default_rng(5)
    n = 400
    X = np.column_stack([np.ones(n), rng.normal(size=n)]); S = rng.uniform(-1, 1, size=(n, 1))
    y = np.where(S[:, 0] > 0, 3.0, 1.0) * X[:, 1] + rng.normal(size=n) * 0.05
    (cond, beta), = mrf_tree(X, S, y, 1.0, min_leaf=n, rng=rng, mtry=1)
    np.testing.assert_allclose(beta, _ridge(X.T @ X, X.T @ y, 1.0, 2))
    leaves = mrf_tree(X, S, y, 0.01, min_leaf=50, rng=np.random.default_rng(0), mtry=1)
    assert len(leaves) > 1
    checked = 0
    for cond, b in leaves:
        lo = max([qq for v, qq, le in cond if not le], default=-1.0)   # region (lo, hi]
        hi = min([qq for v, qq, le in cond if le], default=1.0)
        if hi <= 0 or lo >= 0:   # leaves wholly on one side of the break recover its slope
            assert abs(b[1] - (1.0 if hi <= 0 else 3.0)) < 0.05
            checked += 1
    assert checked >= 2


def test_legendre_basis():
    P = legendre_basis(12, 3)
    np.testing.assert_allclose(P[:, 0], 1.0)
    np.testing.assert_allclose(P[:, 1], np.linspace(-1, 1, 12))
    np.testing.assert_allclose(P[[0, -1], 2], 1.0)


def test_f1_recovers_step_function():
    """F1 (code review 41, F4): boosted trees recover a step in one input, ignoring noise inputs."""
    from forecasting.competition.round2 import f1_group
    rng = np.random.default_rng(5)
    n = 240
    X = rng.normal(size=(n, 4))
    y = np.where(X[:, 0] > 0, 1.0, -1.0) + rng.normal(0, 0.05, n)
    oq = np.array(list(pd.period_range("1960Q1", periods=n, freq="Q")))
    T = oq[-1]
    xq = np.array([[1.0, 0, 0, 0], [-1.0, 0, 0, 0]])
    p = f1_group(X, y, oq, xq, T)
    np.testing.assert_allclose(p, [1.0, -1.0], atol=0.15)


def test_a2_layout_recovers_quarterly_factor_signal():
    """A2's layout (code review 41, F4): numpy input, monthly series first, quarterly target in
    the third month of its quarter, own standardisation, standardize=False. With one monthly
    factor driving both, the quarterly forecast one quarter ahead must follow the factor."""
    from statsmodels.tsa.statespace.dynamic_factor_mq import DynamicFactorMQ
    rng = np.random.default_rng(6)
    nm = 300
    f = np.zeros(nm)
    for t in range(1, nm):
        f[t] = 0.8 * f[t - 1] + rng.normal()
    xm = np.column_stack([f + rng.normal(0, 0.3, nm) for _ in range(3)])
    q = np.full(nm, np.nan)
    for t in range(2, nm, 3):
        q[t] = f[t] + f[t - 1] + f[t - 2] + rng.normal(0, 0.3)
    endog = np.column_stack([xm, q])
    mu, sd = np.nanmean(endog, 0), np.nanstd(endog, 0)
    z = (endog - mu) / sd
    mod = DynamicFactorMQ(z, k_endog_monthly=3, factors={f"y{i}": ["g"] for i in range(1, 5)},
                          factor_orders=1, idiosyncratic_ar1=True, standardize=False)
    res = mod.fit(maxiter=200, disp=False)
    # one-step-ahead predictions of the quarterly values (third months) track the truth
    pred = np.asarray(res.predict())[:, 3] * sd[3] + mu[3]
    third = ~np.isnan(q)
    assert np.corrcoef(pred[third], q[third])[0, 1] > 0.9
