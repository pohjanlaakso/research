"""C2 runner helpers without the model packages (code review 41, F3).

b1_errors must use only outcomes inside y (data up to T), origins from the registered first
origin, and the step-1 forecast made at each origin.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from forecasting.competition.c2.run_c2 import b1_errors, check_r1, first_origin  # noqa: E402


def _b1(origins, vals):
    idx = pd.MultiIndex.from_tuples([("X", str(o), 1) for o in origins], names=["target", "origin", "step"])
    return pd.Series(vals, index=idx)


def test_first_origin_from_settings():
    assert first_origin() == pd.Period("2012Q4", freq="Q")


def test_b1_errors_known_answer_and_no_lookahead():
    q = pd.period_range("2010Q1", "2016Q4", freq="Q")
    y = pd.Series(np.arange(len(q), dtype=float), index=q)
    origins = pd.period_range("2012Q4", "2016Q3", freq="Q")
    b1 = _b1(origins, [float(i) for i in range(len(origins))])
    T = pd.Period("2014Q4", freq="Q")
    yT = y.loc[:T]
    e = b1_errors(yT, b1, "X", T, pd.Period("2012Q4", freq="Q"))
    # origins 2012Q4..2014Q3: 8 errors, y_{o+1} - b1(o)
    exp = [float(y.loc[o + 1] - b1[("X", str(o), 1)]) for o in pd.period_range("2012Q4", "2014Q3", freq="Q")]
    assert e == exp and len(e) == 8
    # outcomes after T never enter: garbage there changes nothing
    y2 = y.copy(); y2.loc[T + 1:] = 1e9
    assert b1_errors(y2.loc[:T], b1, "X", T, pd.Period("2012Q4", freq="Q")) == e


def test_b1_errors_rolling_start_cuts_history():
    q = pd.period_range("2010Q1", "2016Q4", freq="Q")
    y = pd.Series(np.zeros(len(q)), index=q)
    origins = pd.period_range("2012Q4", "2016Q3", freq="Q")
    b1 = _b1(origins, np.ones(len(origins)))
    T = pd.Period("2016Q4", freq="Q")
    e = b1_errors(y.loc["2014Q1":T], b1, "X", T, pd.Period("2012Q4", freq="Q"))
    assert len(e) == len(pd.period_range("2014Q1", "2016Q3", freq="Q"))


def test_check_r1_accepts_committed_csv():
    for w in ("expanding", "rolling"):
        check_r1(pd.read_csv(ROOT / "forecasts" / "competition" / f"{w}.csv"), w)
