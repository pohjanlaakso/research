"""No look-ahead in the competition (design v5 section 8.4, settings.toml [leakage]).

Replace every observation after an origin's data cut-off with random numbers; the data
an origin sees, and each round-1 model's forecast from it, must not change.
"""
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

pytest.importorskip("sklearn")
from forecasting.competition import models as M  # noqa: E402
from forecasting.competition.data import at_origin, cutoff, full_data  # noqa: E402

T = pd.Period("2018Q4", freq="Q")


@pytest.fixture(scope="module")
def pair():
    full = full_data()
    bad = copy.deepcopy(full)
    rng = np.random.default_rng(1)
    q_after = bad.q.index > T
    bad.q.loc[q_after] = rng.normal(5, 3, size=bad.q.loc[q_after].shape)
    m_after = bad.m.index > cutoff(T) - 1
    bad.m.loc[m_after] = rng.normal(5, 3, size=bad.m.loc[m_after].shape)
    bad.io = {y: {k: rng.uniform() for k in v} if y + 3 > T.year else v for y, v in bad.io.items()}
    bad.bis = {y: {k: rng.uniform() for k in v} if y + 2 > T.year else v for y, v in bad.bis.items()}
    return at_origin(full, T), at_origin(bad, T)


def test_origin_data_identical(pair):
    a, b = pair
    pd.testing.assert_frame_equal(a.q, b.q)
    assert a.io == b.io and a.bis == b.bis


@pytest.mark.parametrize("window", [None, T - 39])
def test_models_identical(pair, window):
    a, b = pair
    pa, pb = M.b1(a, start=window, draws=200), M.b1(b, start=window, draws=200)
    pd.testing.assert_frame_equal(pa, pb)
    for side in ("x", "m"):
        np.testing.assert_array_equal(M.b2(a, side, pa, window), M.b2(b, side, pb, window))
        np.testing.assert_array_equal(M.b3(a, side, pa, window)[0], M.b3(b, side, pb, window)[0])
    for tgt in ("FI_EXP_VOL_SA", "FI_IMP_VAL_SA"):
        np.testing.assert_array_equal(M.bench(a, tgt, window), M.bench(b, tgt, window))
        np.testing.assert_array_equal(M.e1(a, tgt, window), M.e1(b, tgt, window))
        for k in ("D1", "D2", "D3"):
            np.testing.assert_array_equal(M.dlin(a, tgt, k, window), M.dlin(b, tgt, k, window))


def test_window_scaling_uses_window_only(pair):
    """D-model standardisation and every fit use only the window: data before the
    rolling window's start must not matter either."""
    a, _ = pair
    start = T - 39
    early = copy.deepcopy(a)
    early.q.loc[early.q.index < start] = 0.0
    for k in ("D1", "D2", "D3"):
        np.testing.assert_array_equal(M.dlin(a, "FI_EXP_VOL_SA", k, start),
                                      M.dlin(early, "FI_EXP_VOL_SA", k, start))
    pa, pe = M.b1(a, start=start, draws=200), M.b1(early, start=start, draws=200)
    pd.testing.assert_frame_equal(pa, pe)
    for side in ("x", "m"):
        np.testing.assert_array_equal(M.b2(a, side, pa, start), M.b2(early, side, pe, start))
        np.testing.assert_array_equal(M.b3(a, side, pa, start)[0], M.b3(early, side, pe, start)[0])
    np.testing.assert_array_equal(M.bench(a, "FI_EXP_VOL_SA", start), M.bench(early, "FI_EXP_VOL_SA", start))


def test_rolling_window_monthly_data_before_start_does_not_matter():
    """Own seasonal adjustment (STL on Customs) and every monthly aggregate use only the
    rolling window's months: changing months before the window must not change the
    origin's data inside the window."""
    full = full_data()
    start = T - 39
    early = copy.deepcopy(full)
    m0 = start.asfreq("M", "start")
    rng = np.random.default_rng(3)
    before = early.m.index < m0
    early.m.loc[before] = rng.normal(5, 3, size=early.m.loc[before].shape)
    a, b = at_origin(full, T, start), at_origin(early, T, start)
    cols = ["cust_x", "cust_m"]
    pd.testing.assert_frame_equal(a.q[cols], b.q[cols])


def test_d_models_invariant_to_indicator_units(pair):
    """D1-D3 standardise inside the window: re-scaling an indicator (log level x 100)
    must leave the forecasts unchanged."""
    a, _ = pair
    b = copy.deepcopy(a)
    b.q["world_trade"] = b.q["world_trade"] * 100
    for k in ("D1", "D2", "D3"):
        np.testing.assert_allclose(M.dlin(a, "FI_EXP_VOL_SA", k), M.dlin(b, "FI_EXP_VOL_SA", k),
                                   rtol=1e-6, atol=1e-8)


def test_c3_forecast_at_origin_unchanged_by_data_after_cutoff():
    """C3 through the real backtest step (origin_forecasts): garbage after T's cut-off
    must leave every model's forecast at T unchanged, C3 included, with C3 trained on
    B2 errors from the earlier origins of a rolling window."""
    from forecasting.competition.backtest import origin_forecasts
    full = full_data()
    bad = copy.deepcopy(full)
    rng = np.random.default_rng(1)
    bad.q.loc[bad.q.index > T] = rng.normal(5, 3, size=bad.q.loc[bad.q.index > T].shape)
    mm = bad.m.index > cutoff(T) - 1
    bad.m.loc[mm] = rng.normal(5, 3, size=bad.m.loc[mm].shape)
    res = []
    for data in (full, bad):
        hist = {"x": {}, "m": {}}; counts = {}
        for k in range(14, 0, -1):          # earlier origins: their data end before T's cut-off
            origin_forecasts(data, T - k, "rolling", hist, counts, draws=100)
        res.append(origin_forecasts(data, T, "rolling", hist, counts, draws=100))
    for tgt in M.TARGETS:
        assert np.abs(res[0][tgt]["C3"] - res[0][tgt]["B2"]).max() > 0   # C3 actually corrects
        for mdl in res[0][tgt]:
            np.testing.assert_array_equal(res[0][tgt][mdl], res[1][tgt][mdl])


def test_release_lagged_months_not_seen():
    """Review round 7, F4: months after a series' own release-lagged cut-off
    (c - lag, c] are unpublished at the origin even though they are before c."""
    full = full_data()
    lagged = [col for col, k in full.lags.items() if k > 0]
    assert lagged, "no monthly series has a release lag; this test would be vacuous"
    bad = copy.deepcopy(full)
    rng = np.random.default_rng(2)
    c = cutoff(T) - 1
    for col in lagged:
        idx = (bad.m.index > c - full.lags[col]) & (bad.m.index <= c)
        bad.m.loc[idx, col] = rng.normal(5, 3, size=idx.sum())
    for start in (None, T - 39):
        pd.testing.assert_frame_equal(at_origin(full, T, start).q, at_origin(bad, T, start).q)
