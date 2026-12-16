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
    rng = np.random.default_rng(seed)
    qi = pd.period_range("1995Q1", "2026Q3", freq="Q")
    mi = pd.period_range("1995-01", "2026-09", freq="M")
    walk = lambda n, s: np.cumsum(rng.normal(scale=s, size=n))  # noqa: E731
    q = pd.DataFrame({c: walk(len(qi), 0.01) for c in P.QUARTERLY_THROUGH_T}, index=qi)
    m = pd.DataFrame({c: 4 + walk(len(mi), 0.01) for c in P.MONTHLY}, index=mi)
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
