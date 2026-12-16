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


# ----------------------------------------------------------------------------- review 0a2246f3 fixes
def test_q_osv_forecast_unchanged_by_data_after_cutoff(full, monkeypatch):
    """F1: the registered leakage test for Q-OSV (end to end, same seed)."""
    from forecasting.competition import round3 as R3
    from forecasting.competition import round6 as R6
    from forecasting.competition.data import cutoff
    T = pd.Period("2016Q2", freq="Q")
    pa, _, _ = R6.q_osv(full, T, "rolling", draws=6, burn=4, thin=3)
    bad = copy.deepcopy(full)
    rng = np.random.default_rng(10)
    bad.q.loc[bad.q.index > T] = rng.normal(5, 3, size=bad.q.loc[bad.q.index > T].shape)
    for col in bad.m.columns:
        after = bad.m.index > cutoff(T) - 1 - bad.lags[col]
        bad.m.loc[after, col] = rng.normal(5, 3, size=int(after.sum()))
    ex = R3.extra_data()
    good = ex["m"].copy()
    try:
        ex["m"].loc[ex["m"].index > cutoff(T) - 1 - full.lags["world_trade"]] = 99.0
        pb, _, _ = R6.q_osv(bad, T, "rolling", draws=6, burn=4, thin=3)
    finally:
        ex["m"].loc[:, :] = good.to_numpy()
    np.testing.assert_array_equal(pa, pb)


class _FakeFull:
    def __init__(self, q):
        self.q = q


def test_scored_crps_loss_and_coverage_known_answer():
    """F2: score_r6.scored on one forecast whose level quantiles are N(100, 2)."""
    from scipy import stats
    from forecasting.competition import score_r6 as SC
    from forecasting.competition.round6 import QUANTS
    q = pd.DataFrame({"x_vol": np.log(np.r_[[90.0, 92.0, 95.0, 99.0, 101.0]])},
                     index=pd.period_range("2019Q1", periods=5, freq="Q"))
    for c in ("m_vol", "x_p", "m_p"):
        q[c] = np.nan
    lv = 100 + 2 * stats.norm.ppf(QUANTS)
    row = {"origin": "2019Q4", "window": "expanding", "target": "FI_EXP_VOL_SA", "model": "X", "step": 1,
           "period": "2020Q1", "log_forecast": np.log(100.0), "q10": np.log(100 + 2 * stats.norm.ppf(.1)),
           "q90": np.log(100 + 2 * stats.norm.ppf(.9)), **{p: np.log(v) for p, v in zip(SC.PCOLS, lv)}}
    sc = SC.scored(pd.DataFrame([row]), _FakeFull(q), "expanding")
    scale = np.mean(np.abs(np.diff([90.0, 92.0, 95.0, 99.0])))
    z = (101 - 100) / 2
    exact = 2 * (z * (2 * stats.norm.cdf(z) - 1) + 2 * stats.norm.pdf(z) - 1 / np.sqrt(np.pi))
    r = sc.iloc[0]
    assert abs(r["loss"] - 1 / scale) < 1e-9
    assert abs(r["crps"] - exact / scale) < 0.02 * exact / scale
    assert r["covered"] == 1.0


def _sc_synth(chal_gain=0.8, bad_cell=None, nan_cell=None, n=40):
    rng = np.random.default_rng(0)
    rows = []
    origins = pd.period_range("2012Q4", periods=n, freq="Q")
    for t in ("FI_EXP_VOL_SA", "FI_IMP_VOL_SA", "FI_EXP_PRICE_SA", "FI_IMP_PRICE_SA"):
        for o in origins:
            for s in range(1, 14):
                base = 1 + rng.random()
                for m, f in (("B1-CPB-L2", 1.0), ("MF-OSV", chal_gain), ("A1", chal_gain)):
                    if bad_cell and m == "MF-OSV" and t == bad_cell[0] and s in bad_cell[1]:
                        f = 1.5
                    v = base * f
                    if nan_cell and m == "MF-OSV" and t == nan_cell[0] and s in nan_cell[1]:
                        v = np.nan
                    rows.append({"target": t, "origin": o, "step": s, "model": m, "loss": v, "crps": v})
    return pd.DataFrame(rows)


def test_stage1_rule_holm_and_missing_cells():
    """F2/F6: wins, the 1.05 veto and a missing cell all decide candidacy as registered."""
    from forecasting.competition import score_r6 as SC
    r = SC.stage1(_sc_synth())
    assert r["MF-OSV.candidate"]["candidate"] and r["MF-OSV.candidate"]["wins"] == 12
    assert r["A1.candidate"]["wins"] == 8
    r = SC.stage1(_sc_synth(bad_cell=("FI_IMP_PRICE_SA", range(6, 14))))
    assert not r["MF-OSV.candidate"]["candidate"]
    r = SC.stage1(_sc_synth(nan_cell=("FI_EXP_VOL_SA", [1, 2])))
    assert not r["MF-OSV.candidate"]["candidate"]
    # Holm step-down over the family of 12, computed by hand from the raw p-values
    c = SC.stage1(_sc_synth(chal_gain=0.995))["r6-mfosv-vs-b1-cpb-l2"]
    keys = sorted(c, key=lambda k: c[k]["p"])
    run = 0.0
    for i, k in enumerate(keys):
        run = max(run, min(1.0, (12 - i) * c[k]["p"]))
        assert abs(c[k]["p_holm"] - run) < 1e-12
    # the A1 family has 8 cells: its smallest p is multiplied by 8
    a = SC.stage1(_sc_synth(chal_gain=0.995))["r6-a1-vs-b1-cpb-l2"]
    k0 = min(a, key=lambda k: a[k]["p"])
    assert len(a) == 8 and abs(a[k0]["p_holm"] - min(1.0, 8 * a[k0]["p"])) < 1e-12


def test_a1_bridge_recursion_known_answer(monkeypatch):
    """F3: target growth = 0.01 + 0.5 x indicator growth exactly; with the indicator's
    months of T+1 published the step-1 forecast must equal the true value."""
    from forecasting.competition import bridge as BR
    T = pd.Period("2015Q4", freq="Q")
    months = pd.period_range("2000-01", (T + 1).asfreq("M", "end"), freq="M")
    rng = np.random.default_rng(3)
    x = pd.Series(np.cumsum(rng.normal(0.002, 0.01, len(months))), index=months)
    xq = x.groupby(x.index.asfreq("Q")).mean()
    yq = pd.Series(np.r_[0.0, np.cumsum(0.01 + 0.5 * np.diff(xq.to_numpy()))] + 9.0, index=xq.index)

    class O:
        q = pd.DataFrame({"x_vol": yq.loc[:T]})
    monkeypatch.setattr(BR, "POOLS", {"FI_EXP_VOL_SA": ("x_vol", ["a", "b"])})
    monkeypatch.setattr(BR, "AUX_DRAWS", 5)
    monkeypatch.setattr(BR, "monthly_pool", lambda full, T_, start, names: pd.DataFrame(
        {"a": x, "b": x * 0.3 + pd.Series(np.cumsum(rng.normal(0, 0.01, len(months))), index=months)}))
    monkeypatch.setattr(BR, "at_origin", lambda full, T_, start: O())
    out, info = BR.a1_origin(None, T, "expanding")
    allp, point = out["FI_EXP_VOL_SA"]
    # equations containing "a" fit exactly; the "b"-only equation does not: check per equation
    per_eq = allp.reshape(3, 5, 13)
    for e in (0, 2):                                   # sets ("a",) and ("a", "b")
        np.testing.assert_allclose(per_eq[e, :, 0], yq.loc[T + 1], atol=1e-8)


def test_b_draw_and_phi_and_outlier_conditionals():
    """F4: _draw_B matches its GLS posterior mean; _draw_phi has the registered prior
    mean; _draw_o flags a 30-sd residual and not a 0.1-sd one."""
    rng = np.random.default_rng(8)
    Tn, n = 200, 3
    m = OSVBVAR(np.zeros((Tn, n)) + 1, np.zeros(n, bool), 1, np.ones(n), np.ones(n), Prior(), seed=2)
    Btrue = np.array([[1, 0, 0], [0.5, 1, 0], [-0.3, 0.2, 1.0]])
    d2 = np.exp(rng.normal(0, .3, (Tn, n)))
    E = np.linalg.solve(Btrue, (np.sqrt(d2) * rng.standard_normal((Tn, n))).T).T
    draws = np.array([m._draw_B(E, d2) for _ in range(2000)])
    j = 2
    Xr = -E[:, :j]; w = 1 / d2[:, j]
    P = np.eye(j) / 10 + (Xr * w[:, None]).T @ Xr
    mean = np.linalg.solve(P, (Xr * w[:, None]).T @ E[:, j])
    sd = np.sqrt(np.diag(np.linalg.inv(P)))
    assert np.all(np.abs(draws[:, j, :j].mean(0) - mean) < 5 * sd / np.sqrt(2000))
    # phi: with h constant the posterior is the prior updated by zero sum of squares
    h = np.zeros((1, n)) - 8
    phis = np.array([m._draw_phi(h) for _ in range(20000)])
    a0, b0 = 2.5, 0.035 * 1.5
    assert abs(phis.mean() - b0 / (a0 - 1)) < 0.003            # mean 0.035
    # outliers
    Et = np.full((2, n), 0.1); Et[0, 0] = 30.0
    os_ = np.array([m._draw_o(Et, np.zeros((2, n)), np.full(n, 0.02)) for _ in range(500)])
    assert (os_[:, 0, 0] > 1).mean() > 0.99 and (os_[:, 1, :] > 1).mean() < 0.05


def test_h_draw_recovers_constant_volatility_and_prior_density_differences():
    """F4: the KSC-mixture volatility step recovers a known constant log variance; the
    Metropolis target's prior on A differs across hyperparameters exactly as the normal
    densities do."""
    from scipy import stats
    rng = np.random.default_rng(12)
    Tn, n = 400, 2
    m = OSVBVAR(np.zeros((Tn + 1, n)) + 1, np.zeros(n, bool), 1, np.full(n, 0.1), np.ones(n), Prior(), seed=4)
    htrue = np.log(0.05 ** 2)
    Et = 0.05 * rng.standard_normal((Tn, n))
    h = np.zeros((Tn, n)) + np.log(0.1 ** 2)
    phi = np.full(n, 1e-4)
    acc = []
    for it in range(300):
        h = m._draw_h(Et, np.ones((Tn, n)), h, phi, np.full(n, np.log(0.1 ** 2)))
        if it >= 100:
            acc.append(h.mean(0))
    assert np.all(np.abs(np.mean(acc, 0) - htrue) < 0.15)
    A = np.random.default_rng(1).normal(0, .2, (n, m.k))
    def mvn(hyp):
        out = 0.0
        for i in range(n):
            P0, lin = m._prior_row(i, *hyp)
            out += stats.multivariate_normal.logpdf(A[i], np.linalg.solve(P0, lin), np.linalg.inv(P0))
        return out
    h1, h2 = (0.2, 1.0, 1.0), (0.5, 3.0, 0.4)
    d_code = m._log_prior_A(A, *h1) - m._log_prior_A(A, *h2)
    assert abs(d_code - (mvn(h1) - mvn(h2))) < 1e-6


def test_forecast_simulator_known_answer():
    """Review 90514e1b F2: with no outliers (p = 0), no volatility drift (phi = 0), B = I
    and constant h, simulated paths have the VAR recursion as mean and exp(h) as step-1
    variance; the first keep_from rows are the in-sample latent months."""
    n, p = 2, 2
    Z = np.cumsum(np.random.default_rng(1).normal(0, .01, (30, n)), 0)
    m = OSVBVAR(Z, np.zeros(n, bool), p, np.full(n, .01), Z[0], Prior(), seed=7)
    A = np.array([[0.6, 0.1, 0.2, 0.0, 0.01], [0.0, 0.5, 0.1, 0.2, -0.02]])
    h = np.log(np.array([0.02, 0.03]) ** 2)
    sims = np.array([m._forecast(A, np.eye(n), h, np.zeros(n), np.zeros(n), 3, keep_from=2) for _ in range(20000)])
    np.testing.assert_array_equal(sims[:, :2], np.repeat(Z[-2:][None], len(sims), 0))
    hist = [Z[-2], Z[-1]]
    for s in range(3):
        mean = A @ np.concatenate([hist[-1], hist[-2], [1.0]])
        hist.append(mean)
        se = np.sqrt(np.exp(h) * (s + 1) * 2 / len(sims))     # generous bound on the mean's error
        assert np.all(np.abs(sims[:, 2 + s].mean(0) - mean) < 5 * se + 1e-12)
    v1 = sims[:, 2].var(0)
    assert np.all(np.abs(v1 / np.exp(h) - 1) < 0.05)


def test_gauss_conditional_matches_precision_form():
    """Review baf29850 F5: the A1 auxiliary BVAR's partial conditioning."""
    from forecasting.competition.bridge import gauss_conditional
    rng = np.random.default_rng(2)
    L = rng.normal(size=(4, 4)); S = L @ L.T + np.eye(4)
    mu = rng.normal(size=4); x = rng.normal(size=4)
    o = np.array([True, False, True, False])
    cm, cv = gauss_conditional(mu, S, o, x)
    P = np.linalg.inv(S)
    u = ~o
    Puu, Puo = P[np.ix_(u, u)], P[np.ix_(u, o)]
    np.testing.assert_allclose(cv, np.linalg.inv(Puu), atol=1e-10)
    np.testing.assert_allclose(cm, mu[u] - np.linalg.solve(Puu, Puo @ (x[o] - mu[o])), atol=1e-10)


def test_monthly_fdem_cpb_and_prior_scales(full):
    """Review baf29850 F5: monthly foreign demand averages to (nearly) the quarterly
    B1-CPB-L2 series; Minnesota scales follow settings_r6 (quarterly AR(1) sd / sqrt 3)."""
    from forecasting.competition import round3 as R3
    from forecasting.competition import round6 as R6
    from forecasting.competition.mfosv import _ar1_sd
    T = pd.Period("2019Q4", freq="Q")
    mm = R6.monthly_inputs(full, T)
    mq = mm["fdem_cpb"].groupby(mm.index.asfreq("Q")).mean()
    q = R3.variables(full, T, None, ["fdem_cpb"])["fdem_cpb"].dropna()
    common = q.index.intersection(mq.index)[:-1]          # quarter T is edge-filled in the quarterly model
    assert np.abs(mq.loc[common] - q.loc[common]).max() < 0.005
    P, _ = R6.mf_panel(full, T, "expanding")
    s, qs, yb = R6.mf_prior_inputs(P, 6)
    i = list(P.columns).index("x_vol")
    xq = P["x_vol"].dropna().to_numpy()
    assert abs(s[i] - _ar1_sd(xq) / np.sqrt(3)) < 1e-15 and abs(qs[i] - _ar1_sd(xq)) < 1e-15 and yb[i] == xq[0]


def test_interval_coverage_recovery_quarterly_mode():
    """Review 2ab85d16 F1 (docs/testing.md): data simulated from a known VAR(1) with
    constant volatility; the sampler's 80% one-step interval must cover the realised
    next value at a rate inside the 99% binomial band around 0.8."""
    from scipy import stats
    n, T, reps = 2, 80, 60
    A1 = np.array([[0.6, 0.2], [0.0, 0.4]])
    hits = 0
    for r in range(reps):
        rng = np.random.default_rng(100 + r)
        Z = np.zeros((T + 1, n))
        for t in range(1, T + 1):
            Z[t] = A1 @ Z[t - 1] + rng.normal(0, 0.01, n)
        m = OSVBVAR(Z[:T], np.zeros(n, bool), 1, np.full(n, 0.01), np.zeros(n) + 1e-3,
                    Prior(p_ab=(2.5, 37.5)), seed=r)
        res = m.run(draws=150, burn=150, thin=1, horizon=1)
        lo, hi = np.quantile(res.paths[:, 0, 0], [0.1, 0.9])
        hits += lo <= Z[T, 0] <= hi
    lo_b, hi_b = stats.binom.ppf([0.005, 0.995], reps, 0.8)
    assert lo_b <= hits <= hi_b, hits
