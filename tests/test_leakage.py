"""Look-ahead leakage tests (Tatu, 2026-12-11: every normalisation, standardisation and
average is fitted within its estimation window only).

The check, `mathcheck.assert_no_lookahead`: replace every observation after the origin
with garbage; anything computed at or before the origin must not move. New window-fitted
code (scalers, rolling windows, combination weights) should add a case here.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import backtest  # noqa: E402
from features.pipeline import ONE_SIDED  # noqa: E402
from features.pipeline import apply as feature_apply  # noqa: E402
from forecasting import models  # noqa: E402
from mathcheck import assert_no_lookahead, quarterly, random_walk_log  # noqa: E402

ORIGIN = "2010Q4"


@pytest.fixture
def y():
    return quarterly(np.exp(random_walk_log(60, drift=0.008)))


# ---- the check itself must catch a leak -------------------------------------------------

def test_check_catches_full_sample_standardisation(y):
    leaky = lambda s: (s - s.mean()) / s.std()          # noqa: E731  fitted on all data
    with pytest.raises(AssertionError):
        assert_no_lookahead(leaky, y, ORIGIN)


def test_check_passes_expanding_window_standardisation(y):
    ok = lambda s: (s - s.expanding().mean()) / s.expanding().std()   # noqa: E731
    assert_no_lookahead(ok, y, ORIGIN)


def test_check_passes_rolling_40_quarter_window(y):
    ok = lambda s: (s - s.rolling(40).mean()) / s.rolling(40).std()   # noqa: E731
    assert_no_lookahead(ok, y, ORIGIN)


def test_check_catches_centred_moving_average(y):
    leaky = lambda s: s.rolling(5, center=True).mean()   # noqa: E731  uses t+1, t+2
    with pytest.raises(AssertionError):
        assert_no_lookahead(leaky, y, ORIGIN)


# ---- repository code --------------------------------------------------------------------

@pytest.mark.parametrize("step", sorted(ONE_SIDED))
def test_one_sided_feature_steps(y, step):
    assert_no_lookahead(lambda s: feature_apply(s, [step]), y, ORIGIN)


@pytest.mark.parametrize("model", ["naive", "drift", "ar", "arima", "ets"])
def test_model_forecast_at_origin_uses_only_data_to_origin(y, model):
    # A forecast made at the origin from the series up to it, as backtest.run does.
    def fc(s):
        train = s.loc[:ORIGIN]
        per = pd.period_range(train.index[-1] + 1, periods=4, freq="Q")
        return models.forecast(train, per, (model,))[model].to_numpy().ravel()
    assert_no_lookahead(fc, y, ORIGIN)


def test_mase_scale_at_origin_uses_only_data_to_origin(y):
    assert_no_lookahead(lambda s: models.mase_scale(s.loc[:ORIGIN]), y, ORIGIN)


def test_backtest_rows_do_not_depend_on_data_after_their_origin(y, monkeypatch):
    # Run the real rolling-origin loop twice: on the series, and with every value after
    # ORIGIN replaced. All rows whose origin is <= ORIGIN must agree except `actual`.
    first = "2009Q4"
    monkeypatch.setattr(backtest, "ALL", ("naive", "drift"))
    monkeypatch.setattr(backtest, "load_specs", lambda: {})
    monkeypatch.setattr(backtest, "load_targets", lambda: ({"t": {"feature": "F"}}, {}))

    def run(series):
        monkeypatch.setattr(backtest, "build", lambda name, specs: series)
        df = backtest.run(first, 3)
        keep = df["origin_period"].map(lambda o: pd.Period(o, freq="Q")) <= pd.Period(ORIGIN, freq="Q")
        return df[keep].drop(columns="actual").reset_index(drop=True)

    poisoned = y.copy()
    poisoned[poisoned.index > pd.Period(ORIGIN, freq="Q")] = 1e6
    a, b = run(y), run(poisoned)
    assert len(a) == 5 * 2 * 3   # origins 2009Q4..2010Q4, two models, three horizons
    pd.testing.assert_frame_equal(a, b)
