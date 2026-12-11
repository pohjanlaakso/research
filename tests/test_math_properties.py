"""Property and invariance tests: relations that must hold for every input.

Pure-function properties are checked with `hypothesis` over generated inputs; model
invariances (which fit statsmodels and are slower) over a fixed parameter grid.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from datalayer import transforms  # noqa: E402
from forecasting import metrics, models  # noqa: E402
from mathcheck import quarterly, random_walk_log  # noqa: E402

finite = st.floats(-1e6, 1e6, allow_nan=False, allow_infinity=False)
positive = st.floats(1e-3, 1e6, allow_nan=False, allow_infinity=False)
alpha = st.sampled_from([0.05, 0.1, 0.2, 0.5])


# ---- Winkler score --------------------------------------------------------------------

@given(lo=finite, width=st.floats(0, 1e6), y=finite, a=alpha)
def test_winkler_at_least_width_and_equal_iff_covered(lo, width, y, a):
    hi = lo + width
    w = metrics.winkler(lo, hi, y, a)
    assert w >= width - 1e-9 * max(1.0, abs(width))
    if lo <= y <= hi:
        assert w == pytest.approx(width)
    else:
        dist = lo - y if y < lo else y - hi
        assert w - width == pytest.approx((2 / a) * dist, rel=1e-9, abs=1e-9 * max(1.0, width))


@given(lo=finite, width=st.floats(0, 1e3), step=st.floats(1e-3, 1e3), a=alpha)
def test_winkler_penalty_grows_with_distance_outside(lo, width, step, a):
    hi = lo + width
    assert metrics.winkler(lo, hi, hi + 2 * step, a) > metrics.winkler(lo, hi, hi + step, a)
    assert metrics.winkler(lo, hi, lo - 2 * step, a) > metrics.winkler(lo, hi, lo - step, a)


# ---- MASE scale -----------------------------------------------------------------------

series_values = arrays(float, st.integers(3, 40), elements=st.floats(-1e4, 1e4))


@given(v=series_values, c=positive, b=finite)
def test_mase_scale_is_scale_equivariant_and_shift_invariant(v, c, b):
    y = quarterly(v)
    s = models.mase_scale(y)
    assert models.mase_scale(c * y) == pytest.approx(c * s, rel=1e-9, abs=1e-9)
    assert models.mase_scale(y + b) == pytest.approx(s, rel=1e-6, abs=1e-6)


@given(v=series_values)
def test_mase_scale_of_reversed_series_is_the_same(v):
    y = quarterly(v)
    assert models.mase_scale(quarterly(v[::-1])) == pytest.approx(models.mase_scale(y))


# ---- Diebold-Mariano -------------------------------------------------------------------

errs = arrays(float, 30, elements=st.floats(-10, 10))


@given(e1=errs, e2=errs, h=st.integers(1, 4))
def test_dm_is_symmetric_and_a_probability(e1, e2, h):
    p = metrics.dm_test(e1, e2, h)
    q = metrics.dm_test(e2, e1, h)
    if np.isnan(p):
        assert np.isnan(q)
    else:
        assert 0.0 <= p <= 1.0
        assert p == pytest.approx(q)


@given(e1=errs, e2=errs, c=st.floats(0.1, 100))
def test_dm_is_invariant_to_rescaling_both_error_series(e1, e2, c):
    p, q = metrics.dm_test(e1, e2, 1), metrics.dm_test(c * e1, c * e2, 1)
    assert (np.isnan(p) and np.isnan(q)) or p == pytest.approx(q, rel=1e-6, abs=1e-9)


# ---- ensemble --------------------------------------------------------------------------

def _member(seed, n=4):
    r = np.random.default_rng(seed)
    p = 100 + r.normal(0, 5, n)
    w = np.abs(r.normal(5, 1, (n, 2)))
    return pd.DataFrame({"point": p, "lo80": p - w[:, 0], "hi80": p + w[:, 0],
                         "lo95": p - w[:, 0] - w[:, 1], "hi95": p + w[:, 0] + w[:, 1]},
                        index=pd.period_range("2030Q1", periods=n, freq="Q"))


@given(seeds=st.lists(st.integers(0, 10_000), min_size=1, max_size=5, unique=True),
       perm_seed=st.integers(0, 1000))
@settings(max_examples=50)
def test_ensemble_is_order_free_bounded_and_keeps_interval_order(seeds, perm_seed):
    members = {f"m{s}": _member(s) for s in seeds}
    e = models.ensemble(members)
    keys = list(members)
    np.random.default_rng(perm_seed).shuffle(keys)
    pd.testing.assert_frame_equal(models.ensemble({k: members[k] for k in keys}), e)
    stack = np.stack([m.to_numpy() for m in members.values()])
    assert (e.to_numpy() >= stack.min(0) - 1e-9).all()
    assert (e.to_numpy() <= stack.max(0) + 1e-9).all()
    assert (e["lo95"] <= e["lo80"]).all() and (e["lo80"] <= e["point"]).all()
    assert (e["point"] <= e["hi80"]).all() and (e["hi80"] <= e["hi95"]).all()


def test_ensemble_of_identical_members_is_that_member():
    m = _member(1)
    pd.testing.assert_frame_equal(models.ensemble({"a": m, "b": m.copy(), "c": m.copy()}), m)


# ---- transforms ------------------------------------------------------------------------

@given(v=arrays(float, 8, elements=st.floats(1, 1e4)), c=st.floats(1e-3, 1e3))
def test_yoy_pct_is_unit_free_and_diff_scales(v, c):
    p = pd.period_range("2020Q1", periods=8, freq="Q").astype(str)
    df, dc = pd.DataFrame({"period": p, "value": v}), pd.DataFrame({"period": p, "value": c * v})
    assert transforms.yoy_pct(dc, "2021Q4", "Q") == pytest.approx(
        transforms.yoy_pct(df, "2021Q4", "Q"), rel=1e-9, abs=1e-9)
    assert transforms.diff(dc, "2021Q4", "Q") == pytest.approx(
        c * transforms.diff(df, "2021Q4", "Q"), rel=1e-9, abs=1e-9)


# ---- model invariances (statsmodels fits; fixed grid) ---------------------------------

FITTED = ("naive", "drift", "ar", "arima", "ets")


@pytest.fixture(scope="module")
def base():
    y = quarterly(np.exp(random_walk_log(80, drift=0.008)))
    per = pd.period_range(y.index[-1] + 1, periods=6, freq="Q")
    return y, per, models.forecast(y, per, FITTED)


@pytest.mark.parametrize("c", [1e-3, 7.5, 1e4])
def test_forecasts_are_equivariant_to_the_units_of_the_series(base, c):
    # Models are fitted to log y. Changing units multiplies y by c, i.e. shifts log y by
    # log c; ARIMA with d = 1 sees identical differences and ETS shifts its level, so
    # every forecast and bound must be multiplied by exactly c. ETS and AIC-selected AR
    # go through a numerical optimiser, hence the tolerance.
    y, per, f = base
    g = models.forecast(c * y, per, FITTED)
    for m in FITTED:
        np.testing.assert_allclose(g[m].to_numpy(), c * f[m].to_numpy(), rtol=1e-3,
                                   err_msg=m)


@pytest.mark.parametrize("m", FITTED)
def test_log_interval_width_does_not_shrink_with_horizon(base, m):
    _, _, f = base
    w80 = np.log(f[m]["hi80"] / f[m]["lo80"]).to_numpy()
    w95 = np.log(f[m]["hi95"] / f[m]["lo95"]).to_numpy()
    assert (np.diff(w80) >= -1e-9).all() and (np.diff(w95) >= -1e-9).all()
    assert (w95 > w80).all()
