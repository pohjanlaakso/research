"""No look-ahead in round two's locally run competitors (A2, A3, F1, F2, F3).

As tests/test_competition_leakage.py: replace every observation after an origin's data
cut-off with random numbers; each model's forecast from that origin must not change.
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
from forecasting.competition.data import cutoff, full_data  # noqa: E402
from forecasting.competition.round2 import origin_forecasts_r2  # noqa: E402

T = pd.Period("2018Q4", freq="Q")


@pytest.mark.parametrize("window", ["expanding", "rolling"])   # review 41, F4
def test_round2_forecasts_ignore_data_after_cutoff(window):
    full = full_data()
    bad = copy.deepcopy(full)
    rng = np.random.default_rng(2)
    q_after = bad.q.index > T
    bad.q.loc[q_after] = rng.normal(5, 3, size=bad.q.loc[q_after].shape)
    # every month after each series' own publication edge at T's cut-off (cut-off minus
    # its release lag), not only after the cut-off (code review 40, F5)
    for col in bad.m.columns:
        after = bad.m.index > cutoff(T) - 1 - bad.lags[col]
        bad.m.loc[after, col] = rng.normal(5, 3, size=int(after.sum()))
    a = origin_forecasts_r2(full, T, window)
    b = origin_forecasts_r2(bad, T, window)
    assert [r[:6] for r in a] == [r[:6] for r in b]
    np.testing.assert_array_equal(np.array([r[6:] for r in a], float), np.array([r[6:] for r in b], float))
