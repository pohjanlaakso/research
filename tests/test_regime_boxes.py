"""explore/regime_boxes.py on synthetic data."""
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

spec = importlib.util.spec_from_file_location("regime_boxes", Path(__file__).parents[1] / "explore" / "regime_boxes.py")
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)
Q = pd.period_range("2013Q1", "2026Q3", freq="Q")
M = pd.period_range("2013-01", "2026-09", freq="M")


def frame(index, value):
    return pd.DataFrame({"period": [f"{p.year}-Q{p.quarter}" if index is Q else str(p) for p in index],
                         "value": np.broadcast_to(np.asarray(value, float), len(index))})


def axes(gdp=2.0, hicp=1.0, lt=1.5, g1=2.5, h1=0.5):
    spf = pd.concat([frame(Q, lt).assign(FCT_HORIZON="LT"), frame(Q, g1).assign(FCT_HORIZON="P9M")])
    return frame(Q, gdp), frame(M, hicp), spf, frame(M[2::3], h1)


def test_box_names_and_ties():
    i = pd.RangeIndex(5)
    got = R.box(pd.Series([1, 1, -1, -1, 0.0], i), pd.Series([-1, 1, 1, -1, 0.0], i))
    assert list(got) == ["goldilocks", "overheating", "stagflation", "low_low", "overheating"]


def test_versions_use_their_own_lines():
    q = R.classify(*axes())
    assert set(q["level"]) == {"goldilocks"}       # 2 > 1.5 growth, 1 < 2 inflation
    assert set(q["surprise"]) == {"stagflation"}   # 2 < 2.5 growth, 1 > 0.5 inflation


def test_level_uses_quarter_mean_and_surprise_the_last_month():
    hicp = np.tile([4.0, 4.0, 0.0], len(Q))
    q = R.classify(*axes(hicp=hicp))
    assert np.allclose(q["hicp_yoy"], 8 / 3) and (q["hicp_yoy_last_month"] == 0).all()
    assert set(q["level"]) == {"overheating"} and set(q["surprise"]) == {"low_low"}


def test_missing_month_is_an_error():
    g, h, s, p = axes()
    with pytest.raises(ValueError, match="missing axis"):
        R.classify(g, h.iloc[:-1], s, p)


def test_implied_price_is_log_value_minus_log_volume():
    rows = [("2020Q1", t, "A2", 1, "2020Q2", v) for t, v in
            {"FI_EXP_VAL_SA": 5.0, "FI_EXP_VOL_SA": 3.0, "FI_IMP_VAL_SA": 4.0, "FI_IMP_VOL_SA": 3.5}.items()]
    out = R.implied_prices(pd.DataFrame(rows, columns=[*R.KEYS, "log_forecast"]))
    assert dict(zip(out["target"], out["log_forecast"])) == {"FI_EXP_PRICE_SA": 2.0, "FI_IMP_PRICE_SA": 0.5}


def scored():
    base = R.CFG["models"]["baseline"]
    o, p = pd.Period("2019Q4", "Q"), pd.period_range("2020Q1", periods=3, freq="Q")
    rows = [(o, "T", m, s, p[s - 1], 1.0, loss, True) for m, ls in {base: (1, 3, 2), "X": (2, 6, 1)}.items()
            for s, loss in zip((1, 2, 3), ls)]
    rows[0] = (*rows[0][:-1], False)   # baseline misses step 1, box a
    return pd.DataFrame(rows, columns=[*R.KEYS, "outcome", "loss", "inside"]), pd.Series(["a", "b", "a"], p)


def test_by_box_uses_the_target_quarter():
    sc, boxes = scored()
    t = R.by_box(sc, boxes).set_index(["group", "box", "model"])
    assert t.loc[("nowcast", "a", "X"), "loss"] == 2 and t.loc[("nowcast", "b", "X"), "loss"] == 6
    assert t.loc[("short", "a", "X"), "ratio_to_baseline"] == 0.5
    assert t.loc[("nowcast", "a", "X"), "quarters"] == 1
    assert ("nowcast", "b", "X") not in R.by_box(sc, boxes, [boxes.index[1]]).set_index(["group", "box", "model"]).index


def test_by_box_refuses_unequal_samples():
    sc, boxes = scored()
    with pytest.raises(ValueError, match="different forecasts"):
        R.by_box(sc.iloc[1:], boxes)


def test_coverage_is_the_baselines_and_thin_boxes_are_flagged():
    sc, boxes = scored()
    t = R.by_box(sc, boxes).set_index(["group", "box", "model"])
    base = R.CFG["models"]["baseline"]
    assert t.loc[("nowcast", "a", base), "coverage80"] == 0 and t.loc[("nowcast", "b", base), "coverage80"] == 1
    assert np.isnan(t.loc[("nowcast", "a", "X"), "coverage80"]) and t["thin"].all()


def test_compare_against_benchmark_and_best_rival():
    m = R.CFG["models"]
    x = pd.DataFrame({"model": [m["baseline"], m["benchmark"], "A2", "C1"], "loss": [1.0, 2.0, 4.0, 0.5],
                      "coverage80": [0.7, np.nan, np.nan, np.nan]})
    assert R.compare(x) == {"mase": 1.0, "coverage80": 0.7, "vs_bench": 0.5, "vs_best_rival": 2.0}


def test_float_noise_does_not_move_a_tie():
    i = pd.RangeIndex(1)
    assert R.box(pd.Series([1.0], i), pd.Series([-4e-16], i))[0] == "overheating"


def test_forecast_files_give_every_model_the_same_forecasts():
    n = R.forecasts().groupby(["target", "model"]).size()
    assert n.nunique() == 1
    m = R.CFG["models"]
    assert set(n["FI_EXP_VOL_SA"].index) == {m["baseline"], m["benchmark"], *m["rivals"]}
    assert set(n["FI_IMP_PRICE_SA"].index) == {m["baseline"], m["benchmark"], *m["rivals"], *m["price_rivals"]}
