"""Round three (B1 variants, forecasting/competition/round3.py): known answers, the prior
for the long run's dummy observations, and no look-ahead."""
import copy
import math
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

pytest.importorskip("scipy")
from forecasting.competition import models as M  # noqa: E402
from forecasting.competition import round3 as R  # noqa: E402
from forecasting.competition.data import at_origin, cutoff, full_data  # noqa: E402

T = pd.Period("2018Q4", freq="Q")


def test_bvar_with_b1_prior_reproduces_b1():
    full = full_data()
    ref = M.b1(at_origin(full, T), draws=200)
    Z = M._contiguous_to_T(R.variables(full, T, None, R.B1_VARS).dropna(), T, "B1")
    paths, info = R.bvar(Z, T, R.SPECS["B1"], draws=200)
    assert abs(info["lambda"] - ref.attrs["hyper"]["lambda"]) < 1e-4 * ref.attrs["hyper"]["lambda"]
    np.testing.assert_allclose(np.median(paths, 0), ref[R.B1_VARS].to_numpy(), atol=1e-5)


def test_h_rows_parse_and_invert():
    names = R.SPECS["B1-PLR"]["vars"]
    Hm = R.h_matrix(R.SPECS["B1-PLR"], names)
    assert Hm.shape == (10, 10)
    np.testing.assert_array_equal(R._expr("x_vol - fdem", names), np.eye(10)[0] - np.eye(10)[4])
    assert R._expr("x_p - tot - yed", ["x_p", "tot", "yed"]).tolist() == [1, -1, -1]
    R.h_matrix(R.SPECS["B1-ALL"], R.SPECS["B1-ALL"]["vars"])     # invertible


def test_plr_dummies_match_eq_3_9():
    """For p = 1 the dummy observation i gives the residual -(H_i ybar0 / phi_i) Pi [H^-1]_.i
    (ECB WP 2132, eq. 3.9: 0 = Pi [H^-1]_.i (H_i ybar0) + phi_i e)."""
    rng = np.random.default_rng(0)
    n = 4
    Y0 = rng.normal(5, 1, size=(10, n))
    Hm = np.array([[1, -1, 0, 0], [0, 1, -1, 0], [0, 0, 1, 0], [0, 0, 0, 1.0]])
    phi = np.array([0.5, 1.0, 2.0, 1.5])
    Yd, Xd = R._plr_dummies(Y0, 1, Hm, phi)
    B1 = rng.normal(size=(n, n)) * 0.2 + np.eye(n)
    Bfull = np.vstack([B1.T, np.zeros((1, n))])                 # rows: lag-1 coefficients, constant
    resid = Yd - Xd @ Bfull
    Pi = B1 - np.eye(n)
    Hi = np.linalg.inv(Hm)
    ybar = Y0[:1].mean(0)
    for i in range(n):
        np.testing.assert_allclose(resid[i], -(Hm[i] @ ybar) / phi[i] * (Pi @ Hi[:, i]), atol=1e-12)


def test_gamma_hyperprior_has_the_stated_mode_and_sd():
    from scipy import stats
    for mode, sd in ((0.2, 0.4), (1.0, 1.0)):
        r = (mode / sd) ** 2
        k = (2 + r + math.sqrt((2 + r) ** 2 - 4)) / 2
        t = mode / (k - 1)
        assert abs((k - 1) * t - mode) < 1e-12 and abs(math.sqrt(k) * t - sd) < 1e-12
        x = np.linspace(0.01, 5, 20000)
        assert abs(x[np.argmax([R._gamma_logpdf(v, mode, sd) for v in x])] - mode) < 1e-3
        assert abs(stats.gamma.std(a=k, scale=t) - sd) < 1e-12


def test_ragged_edge_uses_only_published_months():
    full = full_data()
    c = cutoff(T) - 1
    re = R.ragged_edge(full, T, None, R.B1_VARS)
    for col, v in (("ip_fin", re.get("ip_fin")), ("world_trade", re.get("world_trade"))):
        if v is None:
            continue
        months = pd.period_range((T + 1).asfreq("M", "start"), c - full.lags[col], freq="M")
        assert abs(v - float(full.m[col].reindex(months).dropna().mean())) < 1e-12


@pytest.mark.parametrize("window", ["expanding", "rolling"])
def test_variants_ignore_data_after_cutoff(window, monkeypatch):
    monkeypatch.setattr(M, "DRAWS", 50)
    full = full_data()
    bad = copy.deepcopy(full)
    rng = np.random.default_rng(4)
    after_q = bad.q.index > T
    bad.q.loc[after_q] = rng.normal(5, 3, size=bad.q.loc[after_q].shape)
    for col in bad.m.columns:
        after = bad.m.index > cutoff(T) - 1 - bad.lags[col]
        bad.m.loc[after, col] = rng.normal(5, 3, size=int(after.sum()))
    # the CPB panel and the GDP deflator live outside `full`: perturb them too
    ex = R.extra_data()
    good_m, good_y = ex["m"].copy(), ex["yed"].copy()
    try:
        for model in ("B1-PLR", "B1-PLR-D", "B1-TOT", "B1-CPB", "B1-L2", "B1-RE"):
            a, _ = R.origin_r3(full, T, window, model)
            lagm = cutoff(T) - 1 - full.lags["world_trade"]
            ex["m"].loc[ex["m"].index > lagm] = 99.0
            ex["yed"].loc[ex["yed"].index > T] = 99.0
            b, _ = R.origin_r3(bad, T, window, model)
            ex["m"].loc[:, :] = good_m.to_numpy(); ex["yed"].loc[:] = good_y.to_numpy()
            np.testing.assert_array_equal(np.array([r[6:] for r in a]), np.array([r[6:] for r in b]))
    finally:
        ex["m"].loc[:, :] = good_m.to_numpy(); ex["yed"].loc[:] = good_y.to_numpy()
