"""C1 (LSTM) tests (code review 41, F2).

samples() is checked without torch: targets are y_{t+s} - y_t only for outcomes published
by T, the validation flag marks outcomes in the last VAL quarters, sequences are SEQ long.
The look-ahead test needs torch, so it runs in .github/workflows/c1-tests.yml (the cloud
session cannot install torch); it uses a small network so it finishes in minutes.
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
from forecasting.competition import c1  # noqa: E402
from forecasting.competition.data import cutoff, full_data  # noqa: E402

T = pd.Period("2018Q4", freq="Q")


def test_samples_known_answer():
    q = pd.period_range("2000Q1", "2010Q4", freq="Q")
    X = pd.DataFrame({"dy": np.arange(len(q), dtype=float), "z": 1.0}, index=q)
    y = pd.Series(np.arange(len(q), dtype=float) ** 2, index=q)
    Tq = pd.Period("2008Q4", freq="Q")
    Xs, Y, mk, vf, ends = c1.samples(X.loc[:Tq], y.loc[:Tq], Tq)
    assert Xs.shape[1:] == (c1.SEQ, 2)
    assert ends[0] == q[c1.SEQ - 1] and ends[-1] == Tq
    for i, t in enumerate(ends):
        for s in range(1, c1.M.H + 1):
            pub = t + s <= Tq
            assert mk[i, s - 1] == pub
            if pub:
                assert Y[i, s - 1] == y.loc[t + s] - y.loc[t]
                assert vf[i, s - 1] == ((t + s) > Tq - c1.VAL)
            else:
                assert Y[i, s - 1] == 0
    np.testing.assert_array_equal(Xs[-1], X.loc[:Tq].iloc[-c1.SEQ:].to_numpy())


def test_c1_ignores_data_after_cutoff(monkeypatch):
    pytest.importorskip("torch")
    import torch
    torch.set_num_threads(1)
    monkeypatch.setitem(c1.P, "max_epochs", 5)
    monkeypatch.setitem(c1.P, "seeds", 2)
    monkeypatch.setitem(c1.P, "hidden", [4])
    full = full_data()
    bad = copy.deepcopy(full)
    rng = np.random.default_rng(3)
    after_q = bad.q.index > T
    bad.q.loc[after_q] = rng.normal(5, 3, size=bad.q.loc[after_q].shape)
    for col in bad.m.columns:
        after = bad.m.index > cutoff(T) - 1 - bad.lags[col]
        bad.m.loc[after, col] = rng.normal(5, 3, size=int(after.sum()))
    for window in ("expanding", "rolling"):
        a = c1.origin_c1(full, T, window)
        b = c1.origin_c1(bad, T, window)
        assert [r[:6] for r in a] == [r[:6] for r in b]
        np.testing.assert_array_equal(np.array([r[6:] for r in a], float), np.array([r[6:] for r in b], float))
