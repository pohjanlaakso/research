"""Tests of the P1 price round (forecasting/price/p1round.py)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from forecasting.price import p1round as P


def _ols_se(y, X):
    """OLS coefficients and their classical standard errors (for 4-SE recovery bands)."""
    y, X = np.asarray(y, float), np.asarray(X, float)
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ b
    s2 = e @ e / (len(y) - X.shape[1])
    return b, np.sqrt(np.diag(s2 * np.linalg.inv(X.T @ X)))


def test_long_run_recovers_theta_and_clips():
    rng = np.random.default_rng(1)
    idx = pd.period_range("2000Q1", periods=120, freq="Q")
    a = pd.Series(np.cumsum(rng.normal(size=120)), index=idx)
    b = pd.Series(np.cumsum(rng.normal(size=120)), index=idx)
    p = 0.3 + 0.7 * a + 0.3 * b + rng.normal(scale=0.01, size=120)
    mu, theta = P.long_run(p, a, b)
    _, se = _ols_se(p - b, np.column_stack([np.ones(120), a - b]))
    assert abs(theta - 0.7) < 4 * se[1] and abs(mu - 0.3) < 4 * se[0]
    mu2, theta2 = P.long_run(1.5 * a - 0.5 * b, a, b)      # true theta 1.5: clipped to 1
    assert theta2 == 1.0
    assert mu2 == pytest.approx(float(np.mean((1.5 * a - 0.5 * b - b) - (a - b))))


def test_short_run_restricts_alpha():
    rng = np.random.default_rng(2)
    idx = pd.period_range("2000Q1", periods=80, freq="Q")
    ecm = pd.Series(rng.normal(size=80), index=idx)
    x = pd.Series(rng.normal(size=80), index=idx)
    dp = 0.5 * ecm + 0.2 * x + rng.normal(scale=0.01, size=80)   # wrong-signed gap
    sr = P.short_run(dp, pd.DataFrame({"ecm": ecm, "x": x}))
    assert sr.coef[1 + sr.names.index("ecm")] == 0.0
    _, se = _ols_se(dp, np.column_stack([np.ones(80), x]))    # the restricted fit drops ecm
    assert abs(sr.coef[1 + sr.names.index("x")] - 0.2) < 4 * se[1]
    sr2 = P.short_run(-0.5 * ecm + 0.2 * x, pd.DataFrame({"ecm": ecm, "x": x}))
    assert sr2.coef[1 + sr2.names.index("ecm")] == pytest.approx(-0.5)


def test_ar1_growth_recovers_parameters():
    rng = np.random.default_rng(3)
    g = [0.0]
    for _ in range(400):
        g.append(0.01 + 0.5 * g[-1] + rng.normal(scale=0.001))
    lvl = pd.Series(np.cumsum(g), index=pd.period_range("1900Q1", periods=401, freq="Q"))
    c, phi, _ = P.ar1_growth(lvl)
    gg = np.diff(lvl.to_numpy())
    _, se = _ols_se(gg[1:], np.column_stack([np.ones(len(gg) - 1), gg[:-1]]))
    assert abs(phi - 0.5) < 4 * se[1] and abs(c - 0.01) < 4 * se[0]


def _synthetic_full(seed=4) -> P.Full:
    """Synthetic data in the shapes of full_data(): quarterly logs, monthly levels."""
    rng = np.random.default_rng(seed)
    qi = pd.period_range("1995Q1", "2026Q3", freq="Q")
    mi = pd.period_range("1995-01", "2026-09", freq="M")
    walk = lambda n, s: np.cumsum(rng.normal(scale=s, size=n))  # noqa: E731
    q = pd.DataFrame({c: walk(len(qi), 0.01) for c in P.QUARTERLY_THROUGH_T}, index=qi)
    m = pd.DataFrame({c: np.exp(4 + walk(len(mi), 0.01)) for c in P.MONTHLY}, index=mi)
    return P.Full(q=q, m=m, lags={"w_usd": 2, "f_usd": 2, "n_usd": 2, "neer": 1})


@pytest.mark.parametrize("model", ["PTECM", "P1"])
@pytest.mark.parametrize("window", ["expanding", "rolling"])
def test_no_leakage_after_cutoff(model, window, monkeypatch):
    """Data after the origin's cut-off replaced by random numbers leave the forecast unchanged."""
    monkeypatch.setattr(P, "N_PATHS", 20)
    full = _synthetic_full()
    T = pd.Period("2015Q2", freq="Q")
    rng = np.random.default_rng(9)
    q2, m2 = full.q.copy(), full.m.copy()
    q2.loc[T + 1:] = rng.normal(size=q2.loc[T + 1:].shape)
    c = P.cutoff(T) - 1
    for col in P.MONTHLY:
        m2.loc[m2.index > c - full.lags[col], col] = rng.normal(size=int((m2.index > c - full.lags[col]).sum()))
    bad = P.Full(q=q2, m=m2, lags=full.lags)
    start = P.window_start(window, T)
    assert (start == P.EST_START) == (window == "expanding")
    a = P.forecast(model, P.at_origin(full, T), T, start, np.random.default_rng(0))
    b = P.forecast(model, P.at_origin(bad, T), T, start, np.random.default_rng(0))
    assert [r["log_forecast"] for r in a] == [r["log_forecast"] for r in b]
    assert [r["q10"] for r in a] == [r["q10"] for r in b]
    assert [r["q90"] for r in a] == [r["q90"] for r in b]


def test_p1_is_the_restricted_case():
    full = _synthetic_full(5)
    T = pd.Period("2016Q4", freq="Q")
    f = P.fit("P1", P.at_origin(full, T), T, P.EST_START)
    assert all(theta == 1.0 for _, theta in f.lr.values())
    for sr in f.sr.values():
        assert sr.names == ["ecm", "dp1", "de0"]


def test_ragged_monthly_edge_is_filled():
    full = _synthetic_full(6)
    T = pd.Period("2018Q1", freq="Q")
    pan = P.at_origin(full, T)
    assert pan["w"].last_valid_index() < T          # lag 2: quarter T incomplete at the cut-off
    rows = P.forecast("PTECM", pan, T, P.EST_START, np.random.default_rng(0))
    assert len(rows) == 2 * P.STEPS and all(np.isfinite(r["log_forecast"]) for r in rows)


# ----------------------------------------------------------------------------- known answers
def _hand_fitted(model="P1"):
    idx = pd.period_range("2010Q1", "2010Q4", freq="Q")
    q = pd.DataFrame({"px": [0.0, 0.01, 0.02, 0.03], "pm": [0.0, 0.02, 0.03, 0.05],
                      "d": [0.0, 0.01, 0.02, 0.03], "ulc": [0.0, 0.0, 0.01, 0.01],
                      "w": [0.0, 0.01, 0.03, 0.04], "f": [0.0] * 4, "n": [0.0] * 4,
                      "e": [0.0, 0.0, 0.01, 0.01]}, index=idx)
    srm = P.ShortRun(names=["ecm", "dp1", "de0"], coef=np.array([0.001, -0.1, 0.5, 0.3]), resid=pd.Series(dtype=float))
    srx = P.ShortRun(names=["ecm", "dp1", "de0"], coef=np.array([0.002, -0.2, 0.25, 0.4]), resid=pd.Series(dtype=float))
    ar = {k: (0.004, 0.5, pd.Series(dtype=float)) for k in P.DRIVERS_AR}
    return P.Fitted(model=model, T=idx[-1], q=q, lr={"m": (0.005, 1.0), "x": (-0.01, 1.0)},
                    sr={"m": srm, "x": srx}, ar=ar, de_resid=pd.Series(dtype=float))


def test_recursion_known_answer():
    """Two steps of P1 by hand: drivers AR(1) in growth, e random walk, import first,
    export cost 0.6 ulc + 0.4 pm with the forecast pm, gap from the forecast levels."""
    f = _hand_fitted()
    z = P._extend(f, None)
    T = f.T
    w1 = 0.04 + 0.004 + 0.5 * 0.01            # w: last growth 0.01
    ulc1 = 0.01 + 0.004 + 0.5 * 0.0            # ulc: last growth 0
    ecm_m0 = 0.05 - 0.04 - 0.005               # pm - w - mu at T
    pm1 = 0.05 + 0.001 - 0.1 * ecm_m0 + 0.5 * 0.02 + 0.3 * 0.0
    assert z.at[T + 1, "w"] == pytest.approx(w1)
    assert z.at[T + 1, "e"] == pytest.approx(0.01)
    assert z.at[T + 1, "pm"] == pytest.approx(pm1)
    cx0 = 0.6 * 0.01 + 0.4 * 0.05
    ecm_x0 = 0.03 - cx0 + 0.01
    px1 = 0.03 + 0.002 - 0.2 * ecm_x0 + 0.25 * 0.01 + 0.4 * 0.0
    assert z.at[T + 1, "px"] == pytest.approx(px1)
    ecm_m1 = pm1 - w1 - 0.005
    pm2 = pm1 + 0.001 - 0.1 * ecm_m1 + 0.5 * (pm1 - 0.05)
    assert z.at[T + 2, "pm"] == pytest.approx(pm2)
    cx1 = 0.6 * ulc1 + 0.4 * pm1
    px2 = px1 + 0.002 - 0.2 * (px1 - cx1 + 0.01) + 0.25 * (px1 - 0.03)
    assert z.at[T + 2, "px"] == pytest.approx(px2)


def test_ptecm_forecast_regressors_match_estimation():
    """At every in-sample quarter, the recursion's regressors (_regs_at) equal the
    estimation regressors (_regs) for both sides of the fitted PTECM."""
    pan = _sim_panel(np.random.default_rng(14), n=60)
    T = pan.index[-1]
    f = P.fit("PTECM", pan, T, P.EST_START)
    a = {k: f.q[k].to_numpy(float) for k in P.COLS}
    for side in ("m", "x"):
        est = P._regs("PTECM", side, f.q, P._ecm("PTECM", side, f.q, f.lr[side]))
        assert set(est.columns) == {"ecm", "dp1", "de0", "dw0", "dw1", "dc0", "df0", "dn0"}
        for t in range(2, len(f.q)):
            got = P._regs_at("PTECM", side, a, f.lr[side], t)
            for k in est.columns:
                assert got[k] == pytest.approx(est[k].iloc[t], abs=1e-14), (side, k, t)


def test_ptecm_recursion_known_answer():
    """One step of PTECM's import equation by hand, with every regressor non-zero."""
    f = _hand_fitted("PTECM")
    names = ["ecm", "dp1", "dw0", "dw1", "dc0", "de0", "df0", "dn0"]
    coef = np.array([0.001, -0.1, 0.2, 0.3, 0.1, 0.05, 0.4, 0.02, 0.03])
    f.sr["m"] = P.ShortRun(names=names, coef=coef, resid=pd.Series(dtype=float))
    f.sr["x"] = P.ShortRun(names=names, coef=coef, resid=pd.Series(dtype=float))
    f.lr["m"] = (0.005, 0.7)
    f.q["f"] = [0.0, 0.01, 0.02, 0.04]
    f.q["n"] = [0.0, 0.0, 0.01, 0.03]
    z = P._extend(f, None)
    T = f.T
    g = lambda k: 0.004 + 0.5 * (f.q[k].iloc[-1] - f.q[k].iloc[-2])  # noqa: E731
    w1, d1, f1, n1 = (f.q[k].iloc[-1] + g(k) for k in ("w", "d", "f", "n"))
    ecm0 = 0.05 - 0.005 - 0.7 * 0.04 - 0.3 * 0.03
    pm1 = 0.05 + 0.001 - 0.1 * ecm0 + 0.2 * 0.02 + 0.3 * (w1 - 0.04) + 0.1 * 0.01 \
        + 0.05 * (d1 - 0.03) + 0.4 * 0.0 + 0.02 * (f1 - 0.04) + 0.03 * (n1 - 0.03)
    assert z.at[T + 1, "pm"] == pytest.approx(pm1)


def test_shocks_are_aligned_by_calendar_quarter():
    f = _hand_fitted()
    f.q.loc[f.T, "w"] = np.nan                 # w ends one quarter before T (ragged edge)
    T = f.T
    H = P.STEPS + P.SHOCK_LEAD
    shocks = {k: np.zeros(H) for k in ["m", "x", "e", *P.DRIVERS_AR]}
    shocks["w"][P.SHOCK_LEAD - 1] = 0.1        # the draw for calendar quarter T
    base, hit = P._extend(f, None), P._extend(f, shocks)
    assert hit.at[T, "w"] - base.at[T, "w"] == pytest.approx(0.1)
    shocks2 = {k: np.zeros(H) for k in shocks}
    shocks2["m"][P.SHOCK_LEAD] = 0.1           # calendar quarter T + 1
    assert P._extend(f, shocks2).at[T + 1, "pm"] - base.at[T + 1, "pm"] == pytest.approx(0.1)


def test_p1_parameter_recovery():
    """Simulate P1's import equation and recover alpha and delta."""
    rng = np.random.default_rng(7)
    n = 400
    idx = pd.period_range("1920Q1", periods=n, freq="Q")
    w = np.cumsum(0.003 + rng.normal(scale=0.01, size=n))
    e = np.cumsum(rng.normal(scale=0.02, size=n))
    pm = np.zeros(n)
    for t in range(2, n):
        gap = pm[t - 1] - w[t - 1]
        pm[t] = pm[t - 1] + 0.001 - 0.2 * gap + 0.3 * (pm[t - 1] - pm[t - 2]) + 0.4 * (e[t] - e[t - 1]) \
            + rng.normal(scale=0.004)
    q = pd.DataFrame({"pm": pm, "w": w, "e": e}, index=idx)
    ecm = q["pm"] - q["w"] - (q["pm"] - q["w"]).mean()
    sr = P.short_run(q["pm"].diff(), P._regs("P1", "m", q.assign(px=0.0), ecm))
    b = dict(zip(sr.names, sr.coef[1:]))
    X = P._regs("P1", "m", q.assign(px=0.0), ecm).assign(y=q["pm"].diff()).dropna()
    _, se = _ols_se(X["y"], np.column_stack([np.ones(len(X)), X[sr.names]]))
    se = dict(zip(sr.names, se[1:]))
    assert abs(b["ecm"] + 0.2) < 4 * se["ecm"]
    assert abs(b["de0"] - 0.4) < 4 * se["de0"]
    assert abs(b["dp1"] - 0.3) < 4 * se["dp1"]


# ----------------------------------------------------------------------------- scoring
from forecasting.price import score_p1 as S  # noqa: E402


def test_mase_scale_known_answer():
    idx = pd.period_range("2000Q1", periods=4, freq="Q")
    assert S.mase_scale(pd.Series([1.0, 3.0, 2.0, 6.0], index=idx)) == pytest.approx(7 / 3)


def test_dm_known_answer_h1():
    """hmax = 1: the DM statistic is mean / sqrt(var/n) with the 1/n variance, times the
    HLN factor sqrt((n - 1) / n); the p-value is the t(n-1) lower tail."""
    from scipy import stats
    d = np.array([-0.3, 0.1, -0.2, -0.4, 0.05, -0.1, -0.25, 0.0, -0.15, -0.05])
    n = len(d)
    want = d.mean() / np.sqrt(d.var() / n) * np.sqrt((n - 1) / n)
    stat, p, m = S.dm_one_sided(d, 1)
    assert m == n and stat == pytest.approx(want) and p == pytest.approx(stats.t.cdf(want, n - 1))
    assert S.dm_one_sided(-d, 1)[1] == pytest.approx(1 - p)   # sign: lower challenger loss -> small p


def test_dm_known_answer_h3():
    from scipy import stats
    d = np.array([-0.3, 0.1, -0.2, -0.4, 0.05, -0.1, -0.25, 0.0, -0.15, -0.05, 0.2, -0.3])
    n, h = len(d), 3
    db = d.mean()
    g = [np.sum((d[k:] - db) * (d[:n - k] - db)) / n for k in range(h)]
    var = (g[0] + 2 * ((1 - 1 / 3) * g[1] + (1 - 2 / 3) * g[2])) / n
    want = db / np.sqrt(var) * np.sqrt((n + 1 - 2 * h + h * (h - 1) / n) / n)
    stat, p, _ = S.dm_one_sided(d, h)
    assert stat == pytest.approx(want) and p == pytest.approx(stats.t.cdf(want, n - 1))
    assert np.isnan(S.dm_one_sided(d[:4], h)[1])              # too few origins: untestable


def test_hypothesis_ids_match_the_registered_files():
    import tomllib
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    labels = {"FI_EXP_PRICE_SA": "export price deflator", "FI_IMP_PRICE_SA": "import price deflator"}
    for (c, o, t, g), hid in S.hypothesis_ids().items():
        files = list((root / "hypotheses").glob(f"{hid}-*.md"))
        assert len(files) == 1, hid
        front = tomllib.loads(files[0].read_text().split("+++")[1])
        assert front["title"] == f"P1 round {c} vs {o}: {labels[t]}, {g} horizons"
        assert front["family"] == "p1-price-round"


# ----------------------------------------------------------------------------- intervals and properties
def _sim_panel(rng, n=200):
    """Quarterly logs from P1's own process: drivers AR(1) in growth, e a random walk,
    import price first, export cost 0.6 ulc + 0.4 pm (PTECM nests it with theta = 1)."""
    idx = pd.period_range("2000Q1", periods=n, freq="Q")
    z = {}
    for k in ("w", "ulc", "d", "f", "n"):
        g = np.zeros(n)
        for t in range(1, n):
            g[t] = 0.004 + 0.3 * g[t - 1] + rng.normal(scale=0.01)
        z[k] = np.cumsum(g)
    z["e"] = np.cumsum(rng.normal(scale=0.02, size=n))
    pm, px = np.zeros(n), np.zeros(n)
    for t in range(2, n):
        de = z["e"][t] - z["e"][t - 1]
        pm[t] = pm[t - 1] + 0.001 - 0.2 * (pm[t - 1] - z["w"][t - 1]) + 0.3 * (pm[t - 1] - pm[t - 2]) \
            + 0.4 * de + rng.normal(scale=0.005)
        cx = 0.6 * z["ulc"][t - 1] + 0.4 * pm[t - 1]
        px[t] = px[t - 1] + 0.002 - 0.2 * (px[t - 1] - cx) + 0.2 * (px[t - 1] - px[t - 2]) \
            + 0.3 * de + rng.normal(scale=0.005)
    z["pm"], z["px"] = pm, px
    return pd.DataFrame(z, index=idx)[list(P.COLS)]


@pytest.mark.slow
@pytest.mark.parametrize("model", ["PTECM", "P1"])
def test_interval_coverage_on_own_process(model, monkeypatch):
    """The 10-90% interval covers about 80% of outcomes simulated from the model's process.
    R replications x 2 targets x 3 steps; band 0.8 +- 0.08 (four binomial SDs of R*6 draws
    with a design effect of about 2 for the shared replication). A 70% or 90% interval
    labelled as 80% falls outside it."""
    monkeypatch.setattr(P, "N_PATHS", 200)
    rng = np.random.default_rng(11)
    hits = []
    for r in range(120):
        pan = _sim_panel(rng)
        T = pan.index[-P.STEPS - 1]
        for row in P.forecast(model, pan.loc[:T], T, P.EST_START, np.random.default_rng(r)):
            assert row["q10"] <= row["q90"]
            if row["step"] in (1, 4, 13):
                y = pan.at[pd.Period(row["period"], freq="Q"), P.TARGETS[row["target"]]]
                hits.append(row["q10"] <= y <= row["q90"])
    assert 0.72 <= np.mean(hits) <= 0.88, np.mean(hits)


@pytest.mark.parametrize("model", ["PTECM", "P1"])
def test_forecast_scales_with_units(model, monkeypatch):
    """Every series in other units (levels x 100, so logs + log 100): the log forecast and
    the interval move by log 100, nothing else changes."""
    monkeypatch.setattr(P, "N_PATHS", 50)
    pan = _sim_panel(np.random.default_rng(12), n=100)
    T = pan.index[-P.STEPS - 1]
    a = P.forecast(model, pan.loc[:T], T, P.EST_START, np.random.default_rng(0))
    b = P.forecast(model, pan.loc[:T] + np.log(100), T, P.EST_START, np.random.default_rng(0))
    for ra, rb in zip(a, b):
        for k in ("log_forecast", "q10", "q90"):
            assert rb[k] - ra[k] == pytest.approx(np.log(100), abs=1e-8)


@pytest.mark.parametrize("model", ["PTECM", "P1"])
def test_interval_widens_with_horizon(model, monkeypatch):
    monkeypatch.setattr(P, "N_PATHS", 300)
    pan = _sim_panel(np.random.default_rng(13), n=100)
    T = pan.index[-P.STEPS - 1]
    rows = P.forecast(model, pan.loc[:T], T, P.EST_START, np.random.default_rng(0))
    for tgt in P.TARGETS:
        w = {r["step"]: r["q90"] - r["q10"] for r in rows if r["target"] == tgt}
        assert w[1] > 0 and w[1] <= w[4] <= w[8] <= w[13], w


def test_real_release_lags_are_applied():
    """With the lags full_data() derives from the pinned vintages, monthly data after
    the cut-off minus the lag never reach the panel."""
    full = P.full_data()
    assert set(full.lags) == set(P.MONTHLY) and all(v >= 1 for v in full.lags.values())
    T = pd.Period("2019Q3", freq="Q")
    c = P.cutoff(T) - 1
    m2 = full.m.copy()
    for col in P.MONTHLY:
        m2.loc[m2.index > c - full.lags[col], col] = 1e6
    q2 = full.q.copy()
    q2.loc[T + 1:] = 1e6
    pd.testing.assert_frame_equal(P.at_origin(full, T), P.at_origin(P.Full(q=q2, m=m2, lags=full.lags), T))


# ----------------------------------------------------------------------------- scoring path
def _toy_scoring():
    idx = pd.period_range("2000Q1", periods=8, freq="Q")
    lvl = pd.Series([100.0, 102.0, 101.0, 104.0, 106.0, 105.0, 108.0, 110.0], index=idx)
    rows = []
    for m, bias in (("A", 1.0), ("B", 2.0)):
        for T in idx[3:7]:
            for s in (1, 2):
                rows.append({"origin": T, "period": T + s, "target": "FI_EXP_PRICE_SA", "model": m,
                             "step": s, "log_forecast": np.log(lvl[T] + bias),
                             "q10": np.log(lvl[T] - 1), "q90": np.log(lvl[T] + 3)})
    return lvl, pd.DataFrame(rows)


def test_score_frame_known_answer():
    lvl, bt = _toy_scoring()
    sc = S.score_frame(bt, {"FI_EXP_PRICE_SA": lvl}, "expanding", 40)
    T = pd.Period("2000Q4", freq="Q")
    r = sc[(sc["model"] == "A") & (sc["origin"] == T) & (sc["step"] == 1)].iloc[0]
    scale = (2 + 1 + 3) / 3                       # mean |diff| of 100, 102, 101, 104
    assert r["scale"] == pytest.approx(scale)
    assert r["loss"] == pytest.approx(abs(106.0 - 105.0) / scale)
    assert bool(r["inside"]) is True              # 106 in [103, 107]
    rr = S.score_frame(bt, {"FI_EXP_PRICE_SA": lvl}, "rolling", 2)
    r2 = rr[(rr["model"] == "A") & (rr["origin"] == T) & (rr["step"] == 1)].iloc[0]
    assert r2["scale"] == pytest.approx(3.0)      # last two quarters: 101, 104


def test_score_scale_uses_nothing_after_the_origin():
    lvl, bt = _toy_scoring()
    T = pd.Period("2000Q4", freq="Q")
    bad = lvl.copy()
    bad.loc[T + 1:] = [1e3, -5.0, 7e4, 0.1]
    a = S.score_frame(bt, {"FI_EXP_PRICE_SA": lvl}, "expanding", 40)
    b = S.score_frame(bt, {"FI_EXP_PRICE_SA": bad}, "expanding", 40)
    assert (a.loc[a["origin"] == T, "scale"].to_numpy() == b.loc[b["origin"] == T, "scale"].to_numpy()).all()


def test_group_loss_and_compare():
    lvl, bt = _toy_scoring()
    sc = S.score_frame(bt, {"FI_EXP_PRICE_SA": lvl}, "expanding", 40)
    origins = pd.period_range("2000Q4", "2001Q3", freq="Q")
    ga = S.group_loss(sc, "A", "FI_EXP_PRICE_SA", [1, 2], origins)
    # origin 2001Q3: step 2 is 2002Q1, unpublished in the toy data -> dropped
    assert list(ga.index) == list(pd.period_range("2000Q4", "2001Q2", freq="Q"))
    d = sc[(sc["model"] == "A") & (sc["origin"] == origins[0])]
    assert ga.iloc[0] == pytest.approx(d["loss"].mean())
    gb = S.group_loss(sc, "B", "FI_EXP_PRICE_SA", [1, 2], origins)
    v = S.compare(sc, "A", "B", "FI_EXP_PRICE_SA", [1, 2], origins)
    assert v["n"] == 3 and v["ratio"] == pytest.approx(ga.mean() / gb.mean())
    assert np.isnan(v["p"])                       # n = 3 < 8: untestable
