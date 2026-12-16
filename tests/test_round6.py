"""Round six (settings_r6.toml): MF-OSV / Q-OSV sampler maths, ragged-edge data and leakage."""
import copy
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from forecasting.competition.mfosv import OSVBVAR, Prior, ess, gamma_mode_sd, lagmat  # noqa: E402


class _Zeros:
    """rng stand-in: every normal draw is zero, so a Gaussian draw returns its mean."""
    def standard_normal(self, k):
        return np.zeros(k)


def _toy(seed=1, T=60, n=4, p=3):
    rng = np.random.default_rng(seed)
    Y = np.cumsum(rng.normal(0, .01, (T, n)), 0)
    isq = np.array([False, False, True, True])
    for i in (2, 3):
        q = Y[:, i].reshape(-1, 3).mean(1)
        Y[:, i] = np.nan
        Y[2::3, i] = q
    Y[-2:, 1] = np.nan
    Y[-1, 0] = np.nan
    Y[-3:, 2:] = np.nan
    m = OSVBVAR(Y, isq, p, np.full(n, .01), np.ones(n), Prior(), seed=0)
    A = (np.hstack([np.eye(n) * .9] + [np.eye(n) * .03] * (p - 1) + [np.full((n, 1), .01)])
         + rng.normal(0, .02, (n, n * p + 1)))
    B = np.eye(n)
    B[np.tril_indices(n, -1)] = rng.normal(0, .3, n * (n - 1) // 2)
    d2 = np.exp(rng.normal(-9, .3, (T - p, n)))
    return m, Y, A, B, d2


def test_banded_latent_draw_equals_sparse_reference():
    m, _, A, B, d2 = _toy()
    m2 = copy.deepcopy(m)
    m.rng = _Zeros(); m2.rng = _Zeros()
    m._draw_latent(A, B, d2)
    m2._draw_latent_sparse(A, B, d2)
    np.testing.assert_allclose(m.Z, m2.Z, atol=1e-12)


def test_latent_months_reproduce_quarterly_averages_and_observed_months():
    m, Y, A, B, d2 = _toy()
    m._draw_latent(A, B, d2)                         # a genuine random draw
    for i in (2, 3):
        qa = m.Z[:, i].reshape(-1, 3).mean(1)
        obs = Y[2::3, i]
        ok = ~np.isnan(obs)
        ok[:1] = False                               # the initial quarter is fixed, not drawn
        np.testing.assert_allclose(qa[ok], obs[ok], atol=2e-5)   # 1e-4 x scale measurement error
    for i in (0, 1):
        ok = ~np.isnan(Y[:, i])
        np.testing.assert_array_equal(m.Z[ok, i], Y[ok, i])


def test_row_wise_coefficient_gibbs_matches_joint_gls_posterior():
    """Iterating the row-by-row full conditionals of A (B, volatilities fixed) is a Gibbs
    chain whose mean must equal the joint Gaussian posterior mean of vec(A)."""
    rng = np.random.default_rng(4)
    n, p, T = 2, 1, 80
    Z = np.cumsum(rng.normal(0, .02, (T, n)), 0)
    m = OSVBVAR(Z, np.zeros(n, bool), p, np.full(n, .02), Z[0], Prior(), seed=3)
    B = np.array([[1.0, 0.0], [0.6, 1.0]])
    d2 = np.exp(rng.normal(-8, .5, (T - p, n)))
    hyp = (0.3, 2.0, 2.0)
    Y, X = lagmat(Z, p)
    k = X.shape[1]
    # joint posterior of a = (A_1., A_2.): sum_t (B' D_t^-2 B) kron x_t x_t' + prior
    P = np.zeros((n * k, n * k)); lin = np.zeros(n * k)
    for i in range(n):
        P0, l0 = m._prior_row(i, *hyp)
        P[i * k:(i + 1) * k, i * k:(i + 1) * k] += P0
        lin[i * k:(i + 1) * k] += l0
    for t in range(T - p):
        S = B.T @ np.diag(1 / d2[t]) @ B
        P += np.kron(S, np.outer(X[t], X[t]))
        lin += np.kron(S @ Y[t], X[t])
    mean = np.linalg.solve(P, lin)
    sd = np.sqrt(np.diag(np.linalg.inv(P)))
    A = np.zeros((n, k)); A[:, :n] = np.eye(n)
    draws = []
    for it in range(3000):
        A, _ = m._draw_A(A, B, d2, hyp)
        if it >= 200:
            draws.append(A.reshape(-1).copy())
    est = np.mean(draws, 0)
    assert np.all(np.abs(est - mean) < 6 * sd / np.sqrt(len(draws)) + 1e-12)


def test_recovers_var_coefficients_despite_an_outlier():
    rng = np.random.default_rng(11)
    T, n = 300, 2
    A1 = np.array([[0.7, 0.1], [0.0, 0.5]])
    Z = np.zeros((T, n))
    for t in range(1, T):
        Z[t] = A1 @ Z[t - 1] + rng.normal(0, 0.01, n)
    Z[150, 0] += 0.15                                # a 15-sd one-off outlier
    m = OSVBVAR(Z, np.zeros(n, bool), 1, np.full(n, .01), np.zeros(n) + 1e-3, Prior(), seed=5)
    res = m.run(draws=600, burn=300, thin=5, horizon=3)
    assert res.paths.shape == (120, 3, n) and np.isfinite(res.paths).all()
    assert np.abs(res.info["A_mean"][:, :n] - A1).max() < 0.12
    op = res.info["outlier_prob"]                    # free periods start at t = p = 1
    assert op[149, 0] > 0.9 and np.median(op) < 0.05


def test_quarterly_mode_has_no_latent_values():
    Z = np.cumsum(np.random.default_rng(2).normal(0, .01, (40, 3)), 0)
    m = OSVBVAR(Z, np.zeros(3, bool), 2, np.full(3, .01), Z[0], Prior(p_ab=(2.5, 37.5)), seed=1)
    assert len(m.miss_idx) == 0
    res = m.run(draws=20, burn=10, thin=5, horizon=13)
    assert res.paths.shape == (4, 13, 3)


def test_gamma_mode_sd_and_ess():
    k, t = gamma_mode_sd(0.2, 0.4)
    assert abs((k - 1) * t - 0.2) < 1e-12 and abs(np.sqrt(k) * t - 0.4) < 1e-12
    x = np.random.default_rng(0).normal(size=4000)
    assert 3000 < ess(x) <= 4000 * 1.2
    ar = np.zeros(4000)
    for t in range(1, 4000):
        ar[t] = 0.9 * ar[t - 1] + np.random.default_rng(t).normal()
    assert ess(ar) < 600


def test_osv_priors_are_the_registered_ones():
    import tomllib
    s6 = tomllib.loads((ROOT / "forecasting" / "competition" / "settings_r6.toml").read_text())
    pr = Prior()
    assert pr.p_ab == (2.5, 117.5) and pr.phi_mean == 0.035 and pr.phi_df == 5
    assert pr.lam == (0.2, 0.4) and pr.mu == (1.0, 1.0) and pr.delta == (1.0, 1.0)
    assert s6["models"]["MF-OSV"]["lags_months"] == 6


# ----------------------------------------------------------------------------- data / leakage
@pytest.fixture(scope="module")
def full():
    from forecasting.competition.data import full_data
    return full_data()


def test_mf_panel_ragged_edge_at_latest_origin(full):
    from forecasting.competition import round6 as R6
    from forecasting.competition.data import cutoff
    T = pd.Period("2026Q3", freq="Q")
    P, _ = R6.mf_panel(full, T, "expanding")
    for col, src in (("price_x", "price_x"), ("ip_fin", "ip_fin"), ("world_trade", "world_trade")):
        last = P[col].dropna().index.max()
        assert last == cutoff(T) - 1 - full.lags[src]
    # quarterly series only in third months, up to T
    assert P["x_vol"].dropna().index.max() == T.asfreq("M", "end")
    assert all(m.month % 3 == 0 for m in P["x_vol"].dropna().index)


@pytest.mark.parametrize("window", ["expanding", "rolling"])
def test_mf_panel_ignores_data_after_cutoff(full, window, monkeypatch):
    from forecasting.competition import round3 as R3
    from forecasting.competition import round6 as R6
    from forecasting.competition.data import cutoff
    T = pd.Period("2018Q4", freq="Q")
    a, _ = R6.mf_panel(full, T, window)
    bad = copy.deepcopy(full)
    rng = np.random.default_rng(7)
    bad.q.loc[bad.q.index > T] = rng.normal(5, 3, size=bad.q.loc[bad.q.index > T].shape)
    for col in bad.m.columns:
        after = bad.m.index > cutoff(T) - 1 - bad.lags[col]
        bad.m.loc[after, col] = rng.normal(5, 3, size=int(after.sum()))
    ex = R3.extra_data()
    good = ex["m"].copy()
    try:
        ex["m"].loc[ex["m"].index > cutoff(T) - 1 - full.lags["world_trade"]] = 99.0
        b, _ = R6.mf_panel(bad, T, window)
    finally:
        ex["m"].loc[:, :] = good.to_numpy()
    pd.testing.assert_frame_equal(a, b)


def test_mf_osv_forecast_unchanged_by_data_after_cutoff(full):
    """End to end: same seed, data after the cut-off replaced by noise, same forecast."""
    from forecasting.competition import round3 as R3
    from forecasting.competition import round6 as R6
    from forecasting.competition.data import cutoff
    T = pd.Period("2016Q2", freq="Q")
    fa, _ = R6.mf_osv(full, T, "rolling", draws=6, burn=4, thin=3)
    bad = copy.deepcopy(full)
    rng = np.random.default_rng(9)
    bad.q.loc[bad.q.index > T] = rng.normal(5, 3, size=bad.q.loc[bad.q.index > T].shape)
    for col in bad.m.columns:
        after = bad.m.index > cutoff(T) - 1 - bad.lags[col]
        bad.m.loc[after, col] = rng.normal(5, 3, size=int(after.sum()))
    ex = R3.extra_data()
    good = ex["m"].copy()
    try:
        ex["m"].loc[ex["m"].index > cutoff(T) - 1 - full.lags["world_trade"]] = 99.0
        fb, _ = R6.mf_osv(bad, T, "rolling", draws=6, burn=4, thin=3)
    finally:
        ex["m"].loc[:, :] = good.to_numpy()
    np.testing.assert_array_equal(fa, fb)


def test_quarter_paths_average_months():
    from forecasting.competition import round6 as R6
    T = pd.Period("2020Q1", freq="Q")
    months = 13 * 3
    paths = np.arange(months, dtype=float)[None, :, None].repeat(2, 0)
    qp = R6.quarter_paths(paths, (T + 1).asfreq("M", "start"), T)
    assert qp.shape == (2, 13, 1) and qp[0, 0, 0] == 1.0 and qp[0, 12, 0] == 37.0


# ----------------------------------------------------------------------------- A1 bridge equations
def test_a1_pool_ignores_data_after_cutoff(full):
    from forecasting.competition import bridge as BR
    from forecasting.competition.data import cutoff
    T = pd.Period("2018Q4", freq="Q")
    names = ["cvx", "world_trade", "ip_fin", "price_x", "reer"]
    a = BR.monthly_pool(full, T, BR.START, names)
    bad = copy.deepcopy(full)
    rng = np.random.default_rng(5)
    for col in bad.m.columns:
        after = bad.m.index > cutoff(T) - 1 - bad.lags[col]
        bad.m.loc[after, col] = rng.normal(5, 3, size=int(after.sum()))
    pd.testing.assert_frame_equal(a, BR.monthly_pool(bad, T, BR.START, names))


def test_a1_forecast_unchanged_by_data_after_cutoff(full):
    from forecasting.competition import bridge as BR
    from forecasting.competition.data import cutoff
    T = pd.Period("2017Q1", freq="Q")
    BR_draws = BR.AUX_DRAWS
    BR.AUX_DRAWS = 10
    try:
        a, _ = BR.a1_origin(full, T, "rolling")
        bad = copy.deepcopy(full)
        rng = np.random.default_rng(6)
        bad.q.loc[bad.q.index > T] = rng.normal(5, 3, size=bad.q.loc[bad.q.index > T].shape)
        for col in bad.m.columns:
            after = bad.m.index > cutoff(T) - 1 - bad.lags[col]
            bad.m.loc[after, col] = rng.normal(5, 3, size=int(after.sum()))
        b, _ = BR.a1_origin(bad, T, "rolling")
    finally:
        BR.AUX_DRAWS = BR_draws
    for k in a:
        np.testing.assert_array_equal(a[k][0], b[k][0])


def test_a1_pool_sizes_and_equations(full):
    from forecasting.competition import bridge as BR
    T = pd.Period("2015Q2", freq="Q")
    BR_draws = BR.AUX_DRAWS
    BR.AUX_DRAWS = 5
    try:
        out, info = BR.a1_origin(full, T, "expanding")
    finally:
        BR.AUX_DRAWS = BR_draws
    assert info["FI_EXP_VOL_SA"]["equations"] == 7 + 21 and info["FI_EXP_PRICE_SA"]["equations"] == 3 + 3
    allp, point = out["FI_EXP_VOL_SA"]
    assert allp.shape == (28 * 5, 13) and np.isfinite(allp).all()
    # point = mean of the equations' medians, so it lies inside the pooled range
    assert (point >= allp.min(0)).all() and (point <= allp.max(0)).all()


def test_crps_from_quantiles_matches_closed_form_for_a_normal():
    """CRPS from 99 quantiles of N(0, 1) at y = 0.3 vs the closed form."""
    from scipy import stats
    from forecasting.competition.round6 import QUANTS
    q = stats.norm.ppf(QUANTS)
    y = 0.3
    crps_q = 2 * np.mean(((y < q).astype(float) - QUANTS) * (q - y))
    exact = y * (2 * stats.norm.cdf(y) - 1) + 2 * stats.norm.pdf(y) - 1 / np.sqrt(np.pi)
    assert abs(crps_q - exact) < 0.02
