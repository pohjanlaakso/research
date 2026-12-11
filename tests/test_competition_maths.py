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
    np.testing.assert_allclose(path, np.asarray(res.forecast(M.H)))
