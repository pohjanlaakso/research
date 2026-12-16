"""Tests of the P1 price round (forecasting/price/p1round.py)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from forecasting.price import p1round as P


def test_long_run_recovers_theta_and_clips():
    rng = np.random.default_rng(1)
    idx = pd.period_range("2000Q1", periods=120, freq="Q")
    a = pd.Series(np.cumsum(rng.normal(size=120)), index=idx)
    b = pd.Series(np.cumsum(rng.normal(size=120)), index=idx)
    p = 0.3 + 0.7 * a + 0.3 * b + rng.normal(scale=0.01, size=120)
    mu, theta = P.long_run(p, a, b)
    assert theta == pytest.approx(0.7, abs=0.02) and mu == pytest.approx(0.3, abs=0.05)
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
    assert sr.coef[1 + sr.names.index("x")] == pytest.approx(0.2, abs=0.15)
    sr2 = P.short_run(-0.5 * ecm + 0.2 * x, pd.DataFrame({"ecm": ecm, "x": x}))
    assert sr2.coef[1 + sr2.names.index("ecm")] == pytest.approx(-0.5)


def test_ar1_growth_recovers_parameters():
    rng = np.random.default_rng(3)
    g = [0.0]
    for _ in range(400):
        g.append(0.01 + 0.5 * g[-1] + rng.normal(scale=0.001))
    lvl = pd.Series(np.cumsum(g), index=pd.period_range("1900Q1", periods=401, freq="Q"))
    c, phi, _ = P.ar1_growth(lvl)
    assert phi == pytest.approx(0.5, abs=0.05) and c == pytest.approx(0.01, abs=0.002)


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
def test_no_leakage_after_cutoff(model, monkeypatch):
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
    a = P.forecast(model, P.at_origin(full, T), T, P.EST_START, np.random.default_rng(0))
    b = P.forecast(model, P.at_origin(bad, T), T, P.EST_START, np.random.default_rng(0))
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
    assert b["ecm"] == pytest.approx(-0.2, abs=0.05)
    assert b["de0"] == pytest.approx(0.4, abs=0.05)
    assert b["dp1"] == pytest.approx(0.3, abs=0.1)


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
