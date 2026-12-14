"""Known-answer and no-look-ahead tests for the competition's evaluation maths
(code review findings F6 and F7): DM statistic, ECM coefficient recovery, the
real-time combination, the interval quantiles and the C3 training rows."""
from __future__ import annotations

import math
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from forecasting.competition import models as M  # noqa: E402
from forecasting.competition.backtest import c3_training  # noqa: E402
from forecasting.competition.evaluate import combine, dm_one_sided  # noqa: E402
from forecasting.competition.report import intervals  # noqa: E402


# ---------- DM --------------------------------------------------------------------
def test_dm_hmax1_equals_one_sample_t():
    rng = np.random.default_rng(0)
    d = rng.normal(-0.2, 1.0, 40)
    stat, p, n = dm_one_sided(d, 1)
    ref = stats.ttest_1samp(d, 0.0, alternative="less")
    assert n == 40
    assert math.isclose(stat, ref.statistic, rel_tol=1e-12)
    assert math.isclose(p, ref.pvalue, rel_tol=1e-10)


def test_dm_hand_computed_hmax2():
    d = np.array([-1.0, 0.5, -0.5, -2.0, 1.0, -1.5, 0.0, -0.5, -1.0, 0.5])
    n, h = len(d), 2
    e = d - d.mean()
    g0, g1 = e @ e / n, e[1:] @ e[:-1] / n
    v = (g0 + 2 * 0.5 * g1) / n
    want = d.mean() / math.sqrt(v) * math.sqrt((n + 1 - 2 * h + h * (h - 1) / n) / n)
    stat, p, _ = dm_one_sided(d, h)
    assert math.isclose(stat, want, rel_tol=1e-12)
    assert math.isclose(p, stats.t.cdf(want, n - 1), rel_tol=1e-12)


def test_dm_bartlett_quadratic_form_hmax13():
    """Review round 9, F7: the medium group runs with hmax = 13. The Newey-West variance
    with Bartlett weights equals the quadratic form e' W e / n^2, W_ij = max(0, 1 - |i-j|/hmax),
    an independent way to write the same estimator."""
    rng = np.random.default_rng(3)
    n, h = 60, 13
    d = np.convolve(rng.normal(-0.1, 1.0, n + 4), np.ones(5) / 5, mode="valid")[:n]
    e = d - d.mean()
    i = np.arange(n)
    W = np.clip(1 - np.abs(i[:, None] - i[None, :]) / h, 0, None)
    v = e @ W @ e / n ** 2
    want = d.mean() / math.sqrt(v) * math.sqrt((n + 1 - 2 * h + h * (h - 1) / n) / n)
    stat, p, _ = dm_one_sided(d, h)
    assert math.isclose(stat, want, rel_tol=1e-12)
    assert math.isclose(p, stats.t.cdf(want, n - 1), rel_tol=1e-12)


def test_dm_degenerate_and_short():
    assert math.isnan(dm_one_sided(np.zeros(20), 3)[0])
    assert math.isnan(dm_one_sided(np.ones(5), 1)[0])


# ---------- ECM recovery ----------------------------------------------------------
def test_b2_recovers_ecm_coefficients():
    rng = np.random.default_rng(1)
    n = 4000
    a = np.cumsum(rng.normal(0, 1, n)); b = np.cumsum(rng.normal(0, 1, n))
    true = dict(c=0.1, y1=-0.3, a1=0.3, b1=-0.15, dy1=0.2, da0=0.5, da1=0.1, db0=-0.2, db1=0.05)
    y = np.zeros(n)
    for t in range(2, n):
        y[t] = y[t - 1] + (true["c"] + true["y1"] * y[t - 1] + true["a1"] * a[t - 1]
                           + true["b1"] * b[t - 1] + true["dy1"] * (y[t - 1] - y[t - 2])
                           + true["da0"] * (a[t] - a[t - 1]) + true["da1"] * (a[t - 1] - a[t - 2])
                           + true["db0"] * (b[t] - b[t - 1]) + true["db1"] * (b[t - 1] - b[t - 2])
                           + rng.normal(0, 0.1))
    idx = pd.period_range("1000Q1", periods=n, freq="Q")
    q = pd.DataFrame({"x_vol": y, "fdem": a, "q_comp": b, "d_imp": a, "rel_pm": b}, index=idx)
    _, beta, cols = M.b2(SimpleNamespace(q=q, T=idx[-1]), "x", None, return_fit=True)
    # OLS standard errors from the same design: each estimate within 4 SE of the truth
    f = M._ecm_frame(q, "x").dropna()
    Xm = np.column_stack([np.ones(len(f))] + [f[c] for c in cols])
    res = f["dy"].to_numpy() - Xm @ beta
    s2 = res @ res / (len(res) - Xm.shape[1])
    se = np.sqrt(np.diag(s2 * np.linalg.inv(Xm.T @ Xm)))
    for (k, v), b, e in zip(true.items(), beta, se):
        assert abs(b - v) < 4 * e, (k, b, v, e)


# ---------- combination, intervals, C3 rows: no look-ahead ----------------------------
def _scores(seed=2, n_orig=20):
    rng = np.random.default_rng(seed)
    origins = pd.period_range("2010Q1", periods=n_orig, freq="Q")
    rows = []
    for T in origins:
        for s in (1, 2):
            out = 100 + rng.normal()
            for m, bias in (("BENCH", 1.0), ("B1", 0.2), ("B2", 3.0)):
                f = out + bias + rng.normal(0, 0.1)
                rows.append(dict(target="X", origin=T, step=s, period=T + s, model=m,
                                 outcome=out, forecast=f, log_forecast=math.log(f), scale=1.0,
                                 loss=abs(out - f)))
    return pd.DataFrame(rows)


def _hide_after(sc, T):
    sc = sc.copy()
    late = sc["period"] > T
    sc.loc[late, "outcome"] = sc.loc[late, "outcome"] + 1e3
    sc.loc[late, "loss"] = (sc.loc[late, "outcome"] - sc.loc[late, "forecast"]).abs()
    return sc


def test_combine_uses_only_published_outcomes():
    sc = _scores()
    T = sc["origin"].unique()[14]
    a = combine(sc, members=["B1", "B2"], min_past=8)
    b = combine(_hide_after(sc, T), members=["B1", "B2"], min_past=8)
    ka, kb = a[a["origin"] <= T], b[b["origin"] <= T]
    assert list(ka["members"]) == list(kb["members"])
    np.testing.assert_allclose(ka["forecast"], kb["forecast"])


def test_combine_picks_members_that_beat_benchmark():
    fin = combine(_scores(), members=["B1", "B2"], min_past=8)
    late = fin[fin["origin"] >= fin["origin"].unique()[12]]
    assert set(late["members"]) == {"B1"}
    early = fin[fin["origin"] == fin["origin"].min()]
    assert set(early["members"]) == {"B1+B2"}


def test_combine_falls_back_to_benchmark():
    sc = _scores()
    sc = sc[sc["model"] != "B1"]
    fin = combine(sc, members=["B2"], min_past=8)
    assert fin["members"].iloc[-1] == "BENCH"


def test_intervals_use_only_published_errors():
    sc = _scores()
    fin = combine(sc, members=["B1", "B2"], min_past=8)
    T = sc["origin"].unique()[16]
    hid = combine(_hide_after(sc, T), members=["B1", "B2"], min_past=8)
    a, b = intervals(fin), intervals(hid)
    ka, kb = a[a["origin"] <= T], b[b["origin"] <= T]
    np.testing.assert_allclose(ka[["lo80", "hi80"]].to_numpy(), kb[["lo80", "hi80"]].to_numpy())
    assert ka["lo80"].notna().any()


def test_c3_training_rows_are_published_by_origin():
    idx = pd.period_range("2000Q1", periods=80, freq="Q")
    y = pd.Series(np.arange(80, dtype=float), index=idx)
    hist = {o: (np.zeros(M.H), np.ones((M.H, 3)) * o.ordinal) for o in idx[:60]}
    T = idx[50]
    X, e, org = c3_training(hist, y, T, start=idx[20])
    assert len(e) > 0
    assert (org < T.ordinal).all() and (org >= idx[20].ordinal).all()
    y2 = y.copy(); y2.loc[T + 1:] += 1e6
    X2, e2, _ = c3_training(hist, y2, T, start=idx[20])
    np.testing.assert_array_equal(e, e2)
    np.testing.assert_array_equal(X, X2)


# ---------- model property tests (review round 2, F4) -------------------------------
def test_b1_on_random_walks_forecasts_near_last_value():
    """Independent driftless random walks: the Minnesota-prior BVAR's median path must
    stay close to the last observation (within a few innovation SDs per step)."""
    rng = np.random.default_rng(4)
    n = 160
    idx = pd.period_range("1980Q1", periods=n, freq="Q")
    names = M.B1_VARS + M.IMPORT_DRIVER_VARS
    q = pd.DataFrame({c: np.cumsum(rng.normal(0, 0.01, n)) for c in names}, index=idx)
    pth = M.b1(SimpleNamespace(q=q, T=idx[-1]), draws=200)
    last = q.iloc[-1]
    for c in names:
        dev = np.abs(pth[c].to_numpy() - last[c])
        assert (dev <= 4 * 0.01 * np.sqrt(np.arange(1, M.H + 1)) + 0.01).all(), (c, dev)


def test_c3_learns_a_step_pattern_and_ignores_noise():
    rng = np.random.default_rng(5)
    org = np.repeat(np.arange(60), M.H)
    step = np.tile(np.arange(1, M.H + 1), 60)
    X = np.column_stack([step, rng.normal(size=(len(step), 7))])
    now = np.column_stack([np.arange(1, M.H + 1), np.zeros((M.H, 7))])
    signal = 0.1 * (step > 6)
    corr = M.c3_correction(X, signal + rng.normal(0, 0.01, len(step)), now, org)
    np.testing.assert_allclose(corr, 0.1 * (np.arange(1, M.H + 1) > 6), atol=0.02)
    noise = M.c3_correction(X, rng.normal(0, 0.01, len(step)), now, org)
    assert np.abs(noise).max() < 0.01


def test_c3_too_few_rows_is_b2():
    org = np.repeat(np.arange(9), 2)
    X = np.ones((18, 8))
    assert (M.c3_correction(X, np.ones(18), np.ones((M.H, 8)), org) == 0).all()


def test_b3_recovers_threshold_and_regimes():
    """Simulated threshold ECM: adjustment speed -0.4 when the driver's lagged
    year-on-year change s is at or below 0, -0.05 above. B3 must find a threshold near
    0 and the two error-correction coefficients within 4 standard errors."""
    rng = np.random.default_rng(6)
    n = 3000
    a = np.cumsum(rng.normal(0, 1, n)); b = np.cumsum(rng.normal(0, 1, n))
    y = np.zeros(n)
    for t in range(6, n):
        s = a[t - 1] - a[t - 5]
        ec = y[t - 1] - a[t - 1] + 0.5 * b[t - 1]
        g = -0.4 if s <= 0 else -0.05
        y[t] = y[t - 1] + g * ec + 0.6 * (a[t] - a[t - 1]) + rng.normal(0, 0.2)
    idx = pd.period_range("1000Q1", periods=n, freq="Q")
    q = pd.DataFrame({"x_vol": y, "fdem": a, "q_comp": b, "d_imp": a, "rel_pm": b}, index=idx)
    o = SimpleNamespace(q=q, T=idx[-1])
    tau, clo, chi = M.b3(o, "x", None, return_fit=True)
    # regime OLS standard errors from the same design as b3 (theory-based tolerance)
    _, beta, _ = M.b2(o, "x", None, return_fit=True)
    lr = -beta[2:4] / beta[1]
    f = M._ecm_frame(q, "x")
    f["s"] = q["fdem"].shift(1) - q["fdem"].shift(5)
    f = f.dropna()
    f["ec"] = f["y1"] - lr[0] * f["a1"] - lr[1] * f["b1"]
    X = np.column_stack([np.ones(len(f))] + [f[c] for c in ["ec"] + M.SR])
    yv = f["dy"].to_numpy()
    for mask, c, ec_true in ((f["s"].to_numpy() <= tau, clo, -0.4), (f["s"].to_numpy() > tau, chi, -0.05)):
        Xm, ym = X[mask], yv[mask]
        res = ym - Xm @ c
        se = np.sqrt(np.diag(res @ res / (len(ym) - Xm.shape[1]) * np.linalg.inv(Xm.T @ Xm)))
        assert abs(c[1] - ec_true) < 4 * se[1], (c[1], ec_true, se[1])
        assert abs(c[3] - 0.6) < 4 * se[3], (c[3], se[3])
    # threshold: estimated tau is super-consistent; require it within one tenth of the
    # spread of s (a loose bound: the regime coefficients above are the real check)
    assert abs(tau) < 0.1 * np.std(f["s"]), tau


def test_c3_unknown_previous_error_gives_no_correction():
    org = np.repeat(np.arange(40), M.H)
    X = np.random.default_rng(7).normal(size=(len(org), 8))
    now = np.full((M.H, 8), np.nan)
    assert (M.c3_correction(X, np.ones(len(org)), now, org) == 0).all()


def test_stl_refuses_short_series():
    from forecasting.competition.data import stl_sa
    s = pd.Series(np.arange(30.0), index=pd.period_range("2000-01", periods=30, freq="M"))
    import pytest
    with pytest.raises(ValueError):
        stl_sa(s)


def test_stl_removes_a_fixed_seasonal_pattern():
    from forecasting.competition.data import stl_sa
    n = 120
    pattern = np.tile(np.r_[0.1, -0.05, 0.0, 0.02, -0.03, 0.04, -0.1, 0.0, 0.05, -0.02, 0.01, -0.02], n // 12)
    trend = np.linspace(0, 1, n)
    s = pd.Series(trend + pattern, index=pd.period_range("2000-01", periods=n, freq="M"))
    sa = stl_sa(s)
    assert np.abs(sa.to_numpy() - trend)[12:-12].max() < 0.01


def test_e1_recovers_a_linear_trend_and_forecasts_from_the_filtered_state():
    """Unobserved components on a series with trend slope 0.01 per quarter, a damped
    stochastic cycle and noise: the forecast's average slope must be within 4 standard
    errors of 0.01 (SE from the model's own filtered slope variance), and the forecast
    must equal the forecast from the filtered state at the origin."""
    rng = np.random.default_rng(8)
    n = 200
    c = np.zeros(n)
    for t in range(2, n):
        c[t] = 1.6 * 0.9 * c[t - 1] - 0.81 * c[t - 2] + rng.normal(0, 0.005)
    y = 0.01 * np.arange(n) + c + rng.normal(0, 0.003, n)
    idx = pd.period_range("1970Q1", periods=n, freq="Q")
    q = pd.DataFrame({"x_vol": y}, index=idx)
    path, res = M.e1(SimpleNamespace(q=q, T=idx[-1]), "FI_EXP_VOL_SA", return_fit=True)
    k = res.model.state_names.index("trend")          # the slope state of the local linear trend
    slope = float(res.filtered_state[k, -1])
    se = float(np.sqrt(res.filtered_state_cov[k, k, -1]))
    assert abs(slope - 0.01) < 4 * se, (slope, se)
    # forecast from the filtered state: y_{T+h} = Z F^h a_{T|T}
    Z = np.asarray(res.model["design"]).reshape(1, -1)
    F = np.asarray(res.model["transition"])
    a = res.filtered_state[:, -1]
    manual = []
    for _ in range(M.H):
        a = F @ a
        manual.append(float((Z @ a).item()))
    np.testing.assert_allclose(path, manual, rtol=1e-8, atol=1e-10)
    # and not from the smoothed state (which differs from the filtered one at T in general)
    assert not np.allclose(res.smoothed_state[:, -2], res.filtered_state[:, -2])


def test_e1_grid_recovers_a_known_cycle_period_and_damping():
    """E1 picks cycle period and damping on a fixed grid by profile likelihood. Simulate
    trend + damped stochastic cycle with an on-grid period (16 quarters) and damping
    (0.9) and a long sample: the chosen grid point must be period 16, damping 0.9 or the
    next grid value, and the chosen fit must be finite."""
    rng = np.random.default_rng(1)
    n, lam, rho = 300, 2 * np.pi / 16, 0.9
    c = np.zeros(n); cs = np.zeros(n)
    for t in range(1, n):
        c[t] = rho * (np.cos(lam) * c[t - 1] + np.sin(lam) * cs[t - 1]) + rng.normal(0, 0.01)
        cs[t] = rho * (-np.sin(lam) * c[t - 1] + np.cos(lam) * cs[t - 1]) + rng.normal(0, 0.01)
    y = 0.005 * np.arange(n) + c + rng.normal(0, 0.002, n)
    idx = pd.period_range("1950Q1", periods=n, freq="Q")
    _, res = M.e1(SimpleNamespace(q=pd.DataFrame({"x_vol": y}, index=idx), T=idx[-1]),
                  "FI_EXP_VOL_SA", return_fit=True)
    p = dict(zip(res.model.param_names, res.params))
    assert np.isclose(2 * np.pi / p["frequency.cycle"], 16)
    assert p["damping.cycle"] in (0.8, 0.9, 0.97)          # the true value or a grid neighbour
    assert np.isfinite(res.llf)


def test_e1_skips_non_finite_grid_fits_and_raises_if_all_fail(monkeypatch):
    """A grid point whose likelihood is NaN must never be chosen; if every grid point
    fails, e1 must raise rather than forecast from a failed fit."""
    import pytest
    from statsmodels.tsa.statespace.structural import UnobservedComponents
    rng = np.random.default_rng(3)
    n = 120
    y = 0.01 * np.arange(n) + rng.normal(0, 0.01, n).cumsum() * 0.2
    idx = pd.period_range("1980Q1", periods=n, freq="Q")
    o = SimpleNamespace(q=pd.DataFrame({"x_vol": y}, index=idx), T=idx[-1])
    real_fit = UnobservedComponents.fit
    calls = {"n": 0}

    def first_point_nan(self, *a, **k):
        r = real_fit(self, *a, **k)
        calls["n"] += 1
        if calls["n"] == 1:                    # the first grid point (period 6, damping 0.6)
            r.llf = np.nan
        return r
    monkeypatch.setattr(UnobservedComponents, "fit", first_point_nan)
    _, res = M.e1(o, "FI_EXP_VOL_SA", return_fit=True)
    p = dict(zip(res.model.param_names, res.params))
    assert not (np.isclose(2 * np.pi / p["frequency.cycle"], 6) and p["damping.cycle"] == 0.6)

    def all_nan(self, *a, **k):
        r = real_fit(self, *a, **k)
        r.llf = np.nan
        return r
    monkeypatch.setattr(UnobservedComponents, "fit", all_nan)
    with pytest.raises(RuntimeError, match="no finite likelihood"):
        M.e1(o, "FI_EXP_VOL_SA")


def test_bvar_log_marginal_likelihood_matches_numerical_integral():
    """Known answer for _logml with one variable and one regressor: the closed form
    with dummy-observation priors and per-row scales s_t must equal the integral of the
    heteroskedastic likelihood over the implied Normal-inverse-gamma prior."""
    from scipy import integrate, stats as st
    rng = np.random.default_rng(9)
    T = 12
    X = rng.normal(size=(T, 1)); s = np.where(np.arange(T) > 8, 2.0, 1.0)
    Y = 0.5 * X + 0.3 * s[:, None] * rng.normal(size=(T, 1))
    Xd = np.array([[2.0], [0.0], [1.0]]); Yd = np.array([[1.0], [0.4], [0.3]])
    ll = M._logml(Y, X, Yd, Xd, s)[0]
    # prior implied by the dummies: beta | sig2 ~ N(b0, sig2 / xx), sig2 ~ IG(nu0/2, S0/2)
    xx = (Xd.T @ Xd).item(); b0 = (Xd.T @ Yd).item() / xx
    S0 = float(((Yd - Xd * b0) ** 2).sum()); nu0 = len(Yd) - 1
    y, x = Y[:, 0], X[:, 0]

    def integrand(beta, sig2):
        lik = st.norm.logpdf(y, x * beta, np.sqrt(sig2) * s).sum()
        lp = st.norm.logpdf(beta, b0, np.sqrt(sig2 / xx)) + st.invgamma.logpdf(sig2, nu0 / 2, scale=S0 / 2)
        return np.exp(lik + lp - ll)        # scaled by the closed form: the integral should be 1

    val, _ = integrate.dblquad(integrand, 1e-4, 3.0, lambda _: -1.5, lambda _: 2.5,
                               epsabs=1e-7, epsrel=1e-6)
    assert abs(val - 1) < 1e-3, val


def test_rolling_mase_scale_uses_the_window_only():
    from forecasting.competition.evaluate import attach_outcomes
    from forecasting.competition.data import full_data
    full = full_data()
    import copy
    T = pd.Period("2018Q4", freq="Q"); start = T - 39
    bt = pd.DataFrame([{"origin": str(T), "period": str(T + 1), "target": t, "model": "BENCH",
                        "step": 1, "log_forecast": 10.0} for t in M.TARGETS])
    bad = copy.deepcopy(full)
    early = bad.q.index < start
    for col in M.TARGETS.values():
        bad.q.loc[early, col] = bad.q.loc[early, col] * 1.5
    a = attach_outcomes(bt, full, start_of=lambda _: start)
    b = attach_outcomes(bt, bad, start_of=lambda _: start)
    np.testing.assert_allclose(a["scale"], b["scale"])
    c = attach_outcomes(bt, bad)          # expanding: the early data do matter
    assert not np.allclose(a["scale"], c["scale"])


def test_d_models_recover_a_one_step_linear_rule():
    """Synthetic panel: next quarter's change of the target is 0.5 times this quarter's
    change of one indicator plus small noise. The one-step forecasts of D1-D3 must be
    close to that rule at the origin (within 4 noise SDs plus a shrinkage allowance)."""
    rng = np.random.default_rng(10)
    n = 120
    idx = pd.period_range("1990Q1", periods=n, freq="Q")
    q = pd.DataFrame({c: np.cumsum(rng.normal(0, 0.02, n)) for c in M.INDICATORS}, index=idx)
    dx = q["world_trade"].diff().fillna(0).to_numpy()
    y = np.zeros(n)
    for t in range(1, n):
        y[t] = y[t - 1] + 0.5 * dx[t - 1] + rng.normal(0, 0.002)
    q["x_vol"] = y
    o = SimpleNamespace(q=q, T=idx[-1])
    want = y[-1] + 0.5 * dx[-1]
    for k in ("D1", "D2", "D3"):
        got = M.dlin(o, "FI_EXP_VOL_SA", k)[0]
        assert abs(got - want) < 4 * 0.002 + 0.25 * abs(0.5 * dx[-1]), (k, got, want)


def test_bench_and_e1_shift_equivariant():
    """Review round 8, F3 (docs/testing.md equivariance grid). Adding a constant c to a
    log target multiplies the level by exp(c): the benchmark (AR/ARIMA/ETS on levels,
    each scale-equivariant) and E1 (local linear trend + cycle, location-equivariant)
    must shift their log forecasts by exactly c. ML stops at an optimiser tolerance, so
    'exactly' means a gap far below the forecast's own uncertainty: under 5% of the
    standard deviation of the target's quarterly log change in the same data.
    B1-B3 are not tested here: the Minnesota/SOC/SUR dummies are built from the level
    of the first observations, so a level shift changes the prior by design."""
    import copy
    import warnings
    from forecasting.competition.data import at_origin, full_data
    T = pd.Period("2018Q4", freq="Q")
    a = at_origin(full_data(), T)
    c = 0.7
    for tgt in ("FI_EXP_VOL_SA", "FI_IMP_VAL_SA"):
        col = M.TARGETS[tgt]
        sd = a.q[col].loc[:T].diff().std()
        b = copy.deepcopy(a)
        b.q[col] = b.q[col] + c
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            for f in (M.bench, M.e1):
                gap = np.max(np.abs(f(b, tgt) - f(a, tgt) - c))
                assert gap < 0.05 * sd, (tgt, f.__name__, gap, sd)


def _interval_frame(errs):
    idx = pd.period_range("1950Q1", periods=len(errs) + 1, freq="Q")
    lf = np.full(len(errs), np.log(100.0))
    return pd.DataFrame({"target": "X", "step": 1, "origin": idx[:-1], "period": idx[1:],
                         "log_forecast": lf, "forecast": np.exp(lf), "outcome": np.exp(lf + errs)})


def test_intervals_known_answer_quantiles_and_sign():
    """Review round 11, F3: the bounds are forecast * exp(quantile of past log errors),
    with log error = log(outcome) - log(forecast), so positive past errors put the band
    above the forecast."""
    errs = np.linspace(0.01, 0.2, 30)                    # outcomes always above forecasts
    out = intervals(_interval_frame(errs), min_past=8)
    k = 20                                               # origin 20 sees errors of origins 0..19
    past = errs[:k]
    assert math.isclose(out["lo80"].iloc[k], 100 * math.exp(np.quantile(past, 0.1)), rel_tol=1e-12)
    assert math.isclose(out["hi80"].iloc[k], 100 * math.exp(np.quantile(past, 0.9)), rel_tol=1e-12)
    assert out["lo80"].iloc[k] > 100
    assert out["lo80"].iloc[:8].isna().all() and out["lo80"].iloc[8:].notna().all()


def test_intervals_cover_80pct_on_iid_errors():
    """With i.i.d. log errors the real-time band should hold the outcome about 80% of the
    time. With k past errors, the chance a new draw falls between two empirical quantiles
    is (count of order statistics between them)/(k+1), within 2/(k+1) of 0.8, so the
    average over k = 8..n stays within 2*mean(1/(k+1)) of 0.8; add 4 binomial SE."""
    rng = np.random.default_rng(4)
    n = 600
    out = intervals(_interval_frame(rng.normal(0, 0.05, n)), min_past=8)
    ok = out["lo80"].notna()
    hit = ((out["outcome"] >= out["lo80"]) & (out["outcome"] <= out["hi80"]))[ok]
    m = int(ok.sum())
    bias = 2 * np.mean(1 / (np.arange(8, 8 + m) + 1))
    assert abs(hit.mean() - 0.8) < bias + 4 * math.sqrt(0.8 * 0.2 / m), (hit.mean(), bias, m)


def test_ecm_recursion_matches_estimation_frame():
    """Review round 12, F1: the forecast recursion (_iterate) must build each step's
    regressors exactly as the estimation frame (_ecm_frame, plus B3's s) builds them for
    an observed quarter. Iterate with a recording coefficient function, append the path
    and driver paths to the history, rebuild the frame, and compare row by row."""
    rng = np.random.default_rng(5)
    n = 30
    idx = pd.period_range("2000Q1", periods=n + M.H, freq="Q")
    hist = pd.DataFrame({"x_vol": rng.normal(size=n).cumsum(), "fdem": rng.normal(size=n).cumsum(),
                         "q_comp": rng.normal(size=n).cumsum()}, index=idx[:n])
    fa, fb = rng.normal(size=M.H).cumsum(), rng.normal(size=M.H).cumsum()
    beta = rng.normal(0, 0.1, 9)
    cols = ["y1", "a1", "b1"] + M.SR
    rows = []

    def coef(row):
        rows.append(dict(row))
        return beta[0] + sum(beta[i + 1] * row[c] for i, c in enumerate(cols))
    path = M._iterate(hist, "x", coef, fa, fb)
    full = pd.concat([hist, pd.DataFrame({"x_vol": path, "fdem": fa, "q_comp": fb}, index=idx[n:])])
    f = M._ecm_frame(full, "x")
    f["s"] = full["fdem"].shift(1) - full["fdem"].shift(5)
    for h, row in enumerate(rows):
        t = idx[n + h]
        for c in cols + ["s"]:
            assert math.isclose(row[c], f.loc[t, c], rel_tol=1e-12, abs_tol=1e-12), (h, c)
        assert math.isclose(f.loc[t, "dy"], beta[0] + f.loc[t, cols].to_numpy() @ beta[1:], rel_tol=1e-12)


def test_compare_wiring_known_answer():
    """Review round 14, F1: compare() feeds DM the per-origin mean loss over the group's
    steps, challenger minus incumbent, only for origins with every step of the group
    scored, and uses hmax = the group's longest step."""
    from forecasting.competition.evaluate import GROUPS, compare
    rng = np.random.default_rng(6)
    origins = pd.period_range("2005Q1", periods=40, freq="Q")
    rows = []
    for T in origins:
        for s in range(1, M.H + 1):
            for m, base in (("CH", 1.0), ("IN", 1.3)):
                rows.append(dict(model=m, target="X", origin=T, step=s, loss=base + rng.exponential()))
    sc = pd.DataFrame(rows)
    hole = (sc["origin"] == origins[7]) & (sc["model"] == "CH") & (sc["step"] == max(GROUPS["medium"]))
    sc = sc[~hole]                                   # origin 7 incomplete for CH, medium group
    for g, steps in GROUPS.items():
        w = {m: sc[(sc["model"] == m) & sc["step"].isin(steps)]
             .pivot_table(index="origin", columns="step", values="loss").reindex(columns=steps).dropna()
             for m in ("CH", "IN")}
        idx = w["CH"].index.intersection(w["IN"].index)
        d = (w["CH"].loc[idx].mean(axis=1) - w["IN"].loc[idx].mean(axis=1)).to_numpy()
        want = dm_one_sided(d, max(steps))
        got = compare(sc, "CH", "IN", "X", g)
        assert got["n"] == len(d) == (len(origins) - (g == "medium"))
        assert math.isclose(got["stat"], want[0], rel_tol=1e-12) and got["stat"] < 0
        assert math.isclose(got["p_value"], want[1], rel_tol=1e-12)
        assert math.isclose(got["mean_diff"], d.mean(), rel_tol=1e-12)


def test_bvar_logml_smooth_enough_for_finite_differences():
    """The B1 hyperparameters come from L-BFGS-B with finite-difference gradients
    (step 1e-6). With normal equations the objective carried float noise near 1e-7 on
    log-level data, enough to send the search to different points on different CPUs.
    Second differences at step 1e-6 must be at the size the curvature implies
    (|f''| h^2, tiny here), not noise: below 1e-8."""
    rng = np.random.default_rng(7)
    n, T, p = 10, 90, 4
    Zv = 10 + rng.normal(0, 0.02, (T, n)).cumsum(axis=0)
    Y, X = M._lag(Zv, p)
    sig = np.diff(Zv, axis=0).std(axis=0, ddof=1)
    s = np.ones(len(Y))

    def f(v):
        Yd, Xd = M._dummies(Zv, sig, p, *np.exp(v))
        return M._logml(Y, X, Yd, Xd, s)[0]
    h = 1e-6
    for v in (np.log([0.9, 0.03, 0.47]), np.log([0.2, 1.0, 1.0])):
        for e in np.eye(3):
            d2 = f(v + h * e) - 2 * f(v) + f(v - h * e)
            assert abs(d2) < 1e-8, (v, e, d2)


# ----------------------------------------------------------------------------- edge fill, C3 features
def test_fill_edge_extends_by_ar1_on_differences():
    """Known answer: differences follow d_t = 0.5 + 0.5 d_{t-1} exactly, starting away from
    the fixed point so the slope is identified; the AR(1) fit recovers (0.5, 0.5) and the missing quarters continue that recursion from the last level."""
    idx = pd.period_range("2000Q1", periods=12, freq="Q")
    d = [3.0]                                                     # off the fixed point (1.0)
    for _ in range(8):
        d.append(0.5 + 0.5 * d[-1])
    lvl = np.concatenate([[10.0], 10.0 + np.cumsum(d)])          # 10 observed levels
    q = pd.DataFrame({"z": np.r_[lvl, [np.nan, np.nan]], "w": np.arange(12.0)}, index=idx)
    T = idx[-1]
    out = M.fill_edge(q, ["z"], T)
    d1 = 0.5 + 0.5 * d[-1]
    d2 = 0.5 + 0.5 * d1
    assert np.isclose(out.loc[idx[-2], "z"], lvl[-1] + d1)
    assert np.isclose(out.loc[T, "z"], lvl[-1] + d1 + d2)
    assert np.allclose(out["z"].iloc[:10], lvl)                    # observed values untouched
    assert np.allclose(out["w"], q["w"])                           # other columns untouched
    assert q["z"].isna().sum() == 2                                # input not modified


def test_fill_edge_never_uses_values_after_origin():
    idx = pd.period_range("2000Q1", periods=14, freq="Q")
    base = np.cumsum(np.linspace(1, 2, 14))
    q = pd.DataFrame({"z": base}, index=idx)
    q.loc[idx[9]:idx[11], "z"] = np.nan                            # missing at the edge up to T
    T = idx[11]
    a = M.fill_edge(q, ["z"], T)
    q2 = q.copy()
    q2.loc[idx[12]:, "z"] = 1e6                                    # change what comes after T
    b = M.fill_edge(q2, ["z"], T)
    assert np.allclose(a.loc[:T, "z"], b.loc[:T, "z"])


def test_c3_features_known_answer():
    """Error-correction term with B2's long-run coefficients and the lagged changes."""
    from forecasting.competition.backtest import c3_features
    idx = pd.period_range("2000Q1", periods=8, freq="Q")
    y, a, b = M.SPEC["x"]
    q = pd.DataFrame({y: np.arange(8.0) ** 2, a: 2.0 * np.arange(8.0), b: np.arange(8.0) ** 3,
                      "d_imp": np.ones(8), "rel_pm": np.ones(8), "q_comp": np.arange(8.0) ** 3,
                      "fdem": 2.0 * np.arange(8.0)}, index=idx)
    T = idx[-1]
    beta = np.array([0.0, -0.5, 0.25, 1.0])                        # lr = -beta[2:4]/beta[1] = (0.5, 2)
    X = c3_features(SimpleNamespace(q=q, T=T), "x", beta, prev_err=0.3)
    ec = 49.0 - 0.5 * 14.0 - 2.0 * 343.0
    row = [ec, 49 - 36, 14 - 12, 12 - 10, 343 - 216, 216 - 125, 0.3]
    assert X.shape == (M.H, 8)
    assert np.allclose(X[:, 0], np.arange(1, M.H + 1))
    assert np.allclose(X[:, 1:], np.tile(row, (M.H, 1)))


def test_compare_reports_origins_used():
    """compare() returns the first and last origin of the DM sample (the recorded period)."""
    from forecasting.competition.evaluate import GROUPS, compare
    origins = pd.period_range("2010Q1", periods=30, freq="Q")
    rng = np.random.default_rng(3)
    rows = [dict(model=m, target="X", origin=T, step=s, loss=b + rng.exponential())
            for T in origins for s in range(1, M.H + 1) for m, b in (("CH", 1.0), ("IN", 1.2))]
    sc = pd.DataFrame(rows)
    sc = sc[~((sc["origin"] >= origins[-3]) & (sc["step"] == max(GROUPS["medium"])))]
    r = compare(sc, "CH", "IN", "X", "medium")
    assert (r["first"], r["last"]) == (str(origins[0]), str(origins[-4]))
    assert r["n"] == len(origins) - 3


def test_e1_grid_matches_the_registered_settings():
    """The E1 grid in models.py is the one registered in settings.toml [models.E1]
    (amended 2026-12-14)."""
    import tomllib
    root = Path(__file__).resolve().parents[1]
    s = tomllib.loads((root / "forecasting" / "competition" / "settings.toml").read_text())["models"]["E1"]
    assert list(M.E1_GRID_PERIODS) == s["grid_periods"]
    assert list(M.E1_GRID_DAMPING) == s["grid_damping"]
