"""Tests for features/ on synthetic series (made-up numbers, not data).

The X-13 test runs only where the x13as binary is installed (CI installs it; set
REQUIRE_X13=1 there so a missing binary fails instead of skipping)."""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from features import pipeline, seasonal  # noqa: E402


def synthetic(n=80, seed=0, freq="Q"):
    rng = np.random.default_rng(seed)
    idx = pd.period_range("2000Q1" if freq == "Q" else "2000-01", periods=n, freq=freq)
    per = 4 if freq == "Q" else 12
    season = np.tile(np.linspace(-0.08, 0.08, per), n // per + 1)[:n]
    y = np.exp(5 + 0.01 * np.arange(n) + season + rng.normal(0, 0.01, n))
    return pd.Series(y, index=idx)


def seasonal_strength(s):
    q = s.groupby(s.index.quarter).mean()
    return float(q.max() / q.min() - 1)


def test_read_table_parses_x13_saved_table():
    text = "date\tseries.s11\n------\t-----\n200001\t+0.10E+03\n200002\t+0.11E+03\n"
    s = seasonal.read_table(text, "Q")
    assert list(s.index.astype(str)) == ["2000Q1", "2000Q2"] and s.iloc[1] == 110.0


def test_spec_has_start_period_and_seats_save():
    t = seasonal.spec(synthetic(8), "seats")
    assert "start=2000.1 period=4" in t and "seats{ save=(s10 s11 s12 s13) }" in t
    assert "x11{" in seasonal.spec(synthetic(8), "x11")


def test_stl_removes_most_seasonality():
    s = synthetic()
    r = seasonal.stl(s)
    assert r.method == "stl" and r.label == "MODEL"
    assert seasonal_strength(r.sa) < seasonal_strength(s) / 4


def test_fallback_to_stl_when_binary_missing(monkeypatch):
    monkeypatch.setattr(seasonal, "x13_binary", lambda: None)
    with pytest.warns(UserWarning, match="STL fallback"):
        r = seasonal.seasonal_adjust(synthetic())
    assert r.method == "stl" and any("fallback" in n for n in r.notes)
    with pytest.raises(seasonal.X13Error):
        seasonal.seasonal_adjust(synthetic(), fallback=False)


@pytest.mark.skipif(not seasonal.x13_binary() and os.environ.get("REQUIRE_X13") != "1",
                    reason="x13as not installed")
def test_x13_seats_runs_and_adjusts():
    s = synthetic()
    r = seasonal.x13(s, "seats")
    assert r.method == "x13-seats"
    assert r.sa.notna().all() and len(r.sa) == len(s)
    assert seasonal_strength(r.sa) < seasonal_strength(s) / 4


@pytest.mark.parametrize("step", sorted(pipeline.ONE_SIDED))
def test_one_sided_steps_do_not_look_ahead(step):
    s = synthetic(40)
    short = pipeline.apply(s.iloc[:30], [step])
    full = pipeline.apply(s, [step])
    pd.testing.assert_series_equal(short, full.iloc[:30])


def test_two_sided_steps_revise_the_past_and_are_flagged():
    s = synthetic(40)
    short = pipeline.apply(s.iloc[:30], ["sa_stl"])
    full = pipeline.apply(s, ["sa_stl"])
    assert not np.allclose(short.to_numpy(), full.iloc[:30].to_numpy())
    assert pipeline.is_two_sided({"pipeline": ["sa_stl"]})
    assert pipeline.is_two_sided({"sa": "own", "pipeline": []})
    assert not pipeline.is_two_sided({"sa": "published", "pipeline": ["log", "diff"]})


def test_forecast_input_refuses_two_sided():
    with pytest.raises(ValueError, match="two-sided"):
        pipeline.forecast_input("X", {"X": {"input": "A", "sa": "own"}})


def test_build_selects_one_panel_column_and_labels():
    s = synthetic(8)
    df = pd.DataFrame({"period": list(s.index.astype(str)) * 2,
                       "value": list(s) + list(s * 2),
                       "kind": ["a"] * 8 + ["b"] * 8})
    df.attrs["series_id"] = "T"
    specs = {"F": {"input": "T", "select": {"kind": "b"}, "sa": "published",
                   "pipeline": ["log"]}}
    out = pipeline.build("F", specs, frame=df)
    assert np.allclose(out.to_numpy(), np.log(s.to_numpy() * 2))
    assert out.attrs["label"] == "OBS" and out.attrs["two_sided"] is False
    with pytest.raises(KeyError):
        pipeline.build("F", {"F": {"input": "T", "select": {}}}, frame=df)


def test_unit_root_report_keys_and_white_noise():
    rng = np.random.default_rng(1)
    s = pd.Series(rng.normal(size=200))
    r = pipeline.unit_root_report(s)
    assert set(r) >= {"adf_p", "kpss_p", "verdict", "n"}
    assert r["verdict"] == "stationary"


def test_specs_file_parses_and_names_pinned_inputs():
    import tomllib
    specs = pipeline.load_specs()
    reg = tomllib.loads((ROOT / "data" / "series.toml").read_text())["series"]
    for name, sp in specs.items():
        assert sp["input"] in reg, name
        assert sp.get("sa") in ("published", "own", "none"), name
