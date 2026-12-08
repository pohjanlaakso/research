"""Tests for forecasting/ and its scripts on synthetic series (made-up numbers)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from forecasting import log, metrics, models  # noqa: E402
from forecasting.targets import load_targets, target_periods  # noqa: E402


def series(n=60, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.period_range("2000Q1", periods=n, freq="Q")
    return pd.Series(np.exp(4 + np.cumsum(0.01 + rng.normal(0, 0.02, n))), index=idx)


def test_horizon_from_2026q3_is_13_quarters_to_2029q4():
    _, horizon = load_targets()
    p = target_periods(pd.Period("2026Q3", freq="Q"), horizon)
    assert (str(p[0]), str(p[-1]), len(p)) == ("2026Q4", "2029Q4", 13)
    p = target_periods(pd.Period("2026Q4", freq="Q"), horizon)  # rolls to year + 3
    assert (str(p[0]), str(p[-1])) == ("2027Q1", "2030Q4")
    assert len(target_periods(pd.Period("2026Q3", freq="Q"), {"end": "2027Q2"})) == 3


def test_every_model_gives_ordered_intervals_and_is_deterministic():
    y = series()
    per = pd.period_range(y.index[-1] + 1, periods=5, freq="Q")
    a, b = models.forecast(y, per), models.forecast(y, per)
    assert set(a) == set(models.ALL)
    for m, f in a.items():
        assert list(f.index) == list(per)
        assert (f["lo95"] <= f["lo80"]).all() and (f["lo80"] <= f["point"]).all()
        assert (f["point"] <= f["hi80"]).all() and (f["hi80"] <= f["hi95"]).all(), m
        pd.testing.assert_frame_equal(f, b[m])


def test_ensemble_is_equal_weight_mean_of_members():
    y = series()
    per = pd.period_range(y.index[-1] + 1, periods=3, freq="Q")
    f = models.forecast(y, per)
    mean = sum(f[m] for m in models.MEMBERS) / len(models.MEMBERS)
    pd.testing.assert_frame_equal(f["ensemble"], mean)


def test_forecast_refuses_gap_and_nonpositive():
    y = series()
    with pytest.raises(ValueError, match="must follow"):
        models.forecast(y, pd.period_range(y.index[-1] + 2, periods=2, freq="Q"))
    with pytest.raises(ValueError, match="positive"):
        models.forecast(-y, pd.period_range(y.index[-1] + 1, periods=2, freq="Q"))


def test_mase_scale_and_winkler():
    assert models.mase_scale(pd.Series([1.0, 3.0, 2.0])) == pytest.approx(1.5)
    assert metrics.winkler(0.0, 2.0, 1.0, 0.2) == 2.0
    assert metrics.winkler(0.0, 2.0, 3.0, 0.2) == pytest.approx(2.0 + 10.0)


def test_summarise_mase_coverage_and_relative_rmse():
    rows = []
    for o in range(10):
        for m, err in (("naive", 2.0), ("ar", 1.0)):
            rows.append({"target": "T", "model": m, "horizon": 1, "origin_period": str(o),
                         "point": 10.0, "lo80": 9.5, "hi80": 10.5 + (m == "ar") * 2,
                         "lo95": 9.0, "hi95": 13.0, "actual": 10.0 + err,
                         "scale": 2.0, "last": 9.0})
    s = metrics.summarise(pd.DataFrame(rows)).set_index("model")
    assert s.loc["naive", "mase"] == 1.0 and s.loc["ar", "mase"] == 0.5
    assert s.loc["ar", "cov80"] == 1.0 and s.loc["naive", "cov80"] == 0.0
    assert s.loc["ar", "rel_rmse_vs_naive"] == pytest.approx(0.5)
    assert s.loc["ar", "dir_acc"] == 1.0


def test_dm_test_detects_clear_difference():
    rng = np.random.default_rng(2)
    e1, e2 = rng.normal(0, 1, 80), rng.normal(0, 3, 80)
    assert metrics.dm_test(e1, e2, 1) < 0.01
    assert np.isnan(metrics.dm_test(e1[:5], e2[:5], 1))


def good_row(**over):
    r = {"run_id": "r", "created_utc": "2001-01-01T00:00:00Z", "commit": "c", "model": "naive",
         "target": "T", "target_series": "X_Q", "target_select": "{}",
         "origin_period": "2001Q1", "target_period": "2001Q3", "horizon": "2",
         "point": "10", "lo80": "9", "hi80": "11", "lo95": "8", "hi95": "12", "last": "10",
         "mase_scale": "1", "input_vintages": "X_Q@2001-01-01",
         "produced_by": "scripts/run_forecasts.py"}
    r.update(over)
    return r


def test_row_errors():
    assert log.row_errors(good_row()) == []
    assert any("bounds" in e for e in log.row_errors(good_row(lo80="10.5")))
    assert any("horizon" in e for e in log.row_errors(good_row(horizon="3")))
    assert any("ID@YYYY-MM-DD" in e for e in log.row_errors(good_row(input_vintages="X_Q")))
    assert any("non-finite" in e for e in log.row_errors(good_row(hi95="inf")))


def test_log_is_append_only(tmp_path, monkeypatch):
    import check_forecast_log as cfl
    path = tmp_path / "log.csv"
    log.append([good_row(), good_row(target_period="2001Q2", horizon="1")], path)
    monkeypatch.setattr(log, "LOG", path)
    monkeypatch.setattr(log.read_rows, "__defaults__", (path,))
    monkeypatch.setattr(cfl, "data_errors", lambda rows, new: [])
    base = log.read_rows(path)
    monkeypatch.setattr(cfl, "base_rows", lambda b: base)
    log.append([good_row(run_id="r2")], path)
    assert cfl.check("main") == []
    rows = log.read_rows(path)
    rows[0]["point"] = "10.1"
    path.unlink()
    log.append(rows, path)
    assert any("append-only" in e for e in cfl.check("main"))


def test_committed_log_is_valid():
    """The committed log passes the data-free row checks (CI runs the full check)."""
    rows = log.read_rows()
    assert all(log.row_errors(r) == [] for r in rows)
