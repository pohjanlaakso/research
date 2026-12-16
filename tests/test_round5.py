"""Round five (settings_r5.toml): the two registered specs, the scored round per origin,
first/latest release truth, the MASE ratio and the acceptance rule, on hand-made data."""
from __future__ import annotations

import math

import pandas as pd
import pytest

from forecasting.competition import round5 as R5
from forecasting.competition import round4 as R4


def test_specs_are_baseline_plus_three_changes():
    s = R5.specs()
    base, chal = s[R5.INCUMBENT], s[R5.CHALLENGER]
    assert base == R4.start_spec()
    assert chal["p"] == base["p"] == 2 and chal["start"] == base["start"] and chal["prior"] == base["prior"]
    assert "fdem_cpb" in base["vars"] and "fdem_cpb" not in chal["vars"]
    assert set(chal["vars"]) - set(base["vars"]) == {"price_x", "price_m", "fdem_ea", "fdem_rw"}
    assert set(base["vars"]) - set(chal["vars"]) == {"fdem_cpb"}


def test_settings_aimed_and_groups():
    p = R5.settings()["protocol"]
    assert set(p["aimed"]) == {"FI_EXP_PRICE_SA", "FI_IMP_PRICE_SA", "FI_EXP_VOL_SA"}
    assert p["decision_groups"] == ["nowcast", "short"]


def _row(run, origin, model, tgt, h, point, scale=1.0):
    o = pd.Period(origin, freq="Q")
    return {"run_id": run, "origin_period": origin, "model": model, "target": tgt,
            "target_period": str(o + h), "horizon": str(h), "point": str(point),
            "mase_scale": str(scale)}


def test_scored_round_is_first_run_per_origin():
    rows = [_row("a", "2026Q3", "B1-CPB-L2", "FI_EXP_VOL_SA", 1, 1),
            _row("b", "2026Q3", "B1-CPB-L2", "FI_EXP_VOL_SA", 1, 2),
            _row("c", "2026Q4", "B1-CPB-L2", "FI_EXP_VOL_SA", 1, 3)]
    d = R5.scored_rounds(rows)
    assert sorted(d["run_id"]) == ["a", "c"]


def _qna(rows):
    return pd.DataFrame(rows, columns=["period", "value", "taloustoimi_1_20180101", "contentscode"])


def test_truth_first_and_latest_and_deflator():
    v1 = _qna([("2026Q4", 100.0, "P6K", "kausitvv2015"), ("2026Q4", 110.0, "P6K", "kausitcp")])
    v2 = _qna([("2026Q4", 102.0, "P6K", "kausitvv2015"), ("2026Q4", 120.0, "P6K", "kausitcp"),
               ("2027Q1", 105.0, "P6K", "kausitvv2015"), ("2027Q1", 126.0, "P6K", "kausitcp")])
    series = {"FI_QNA_EXP_Q": [("2027-06-01", v2), ("2027-03-01", v1)]}   # out of order on purpose
    first, latest = R5.truth(series, "FI_EXP_VOL_SA")
    assert first == {"2026Q4": 100.0, "2027Q1": 105.0}
    assert latest == {"2026Q4": 102.0, "2027Q1": 105.0}
    fp, lp = R5.truth(series, "FI_EXP_PRICE_SA")
    assert fp["2026Q4"] == pytest.approx(1.1) and lp["2026Q4"] == pytest.approx(120 / 102)
    assert fp["2027Q1"] == pytest.approx(1.2)


def test_ratio_and_acceptance_known_answer():
    v = _qna([("2026Q4", 100.0, "P6K", "kausitvv2015"), ("2027Q1", 100.0, "P6K", "kausitvv2015")])
    series = {"FI_QNA_EXP_Q": [("2027-06-01", v)]}
    rows = []
    for m, err in (("B1-CPB-L2", 4.0), ("R5-ADDON", 2.0)):
        rows += [_row("r1", "2026Q3", m, "FI_EXP_VOL_SA", h, 100 + err, scale=2.0) for h in (1, 2, 3)]
    sc = R5.scored(rows, series)
    # horizon 3 (2027Q2) is unpublished: NaN, left out
    assert sc[sc["horizon"] == 3]["loss_first"].isna().all()
    r = R5.ratios(sc)
    assert r[("FI_EXP_VOL_SA", "nowcast")] == {"ratio": 0.5, "n": 2}
    assert ("FI_EXP_VOL_SA", "short") not in r
    cells = {("a", "nowcast"): {"ratio": 0.8}, ("b", "nowcast"): {"ratio": 1.0},
             ("a", "short"): {"ratio": 0.9}, ("b", "short"): {"ratio": 1.04},
             ("c", "nowcast"): {"ratio": 1.02}, ("c", "short"): {"ratio": 0.99}}
    ok, gm = R5.accept(cells, ["a", "b"], ["nowcast", "short"], targets=["a", "b", "c"])
    assert ok and gm["nowcast"] == pytest.approx(math.sqrt(0.8))
    # a non-aimed cell above 1.05 vetoes
    ok, _ = R5.accept({**cells, ("c", "short"): {"ratio": 1.06}}, ["a", "b"], ["nowcast", "short"],
                      targets=["a", "b", "c"])
    assert not ok
    # a missing non-aimed cell fails the rule
    ok, _ = R5.accept({k: v for k, v in cells.items() if k != ("c", "short")}, ["a", "b"],
                      ["nowcast", "short"], targets=["a", "b", "c"])
    assert not ok
    ok, gm = R5.accept({("a", "nowcast"): {"ratio": 0.9}}, ["a"], ["nowcast", "short"], targets=["a"])
    assert not ok and math.isnan(gm["short"])   # a decision group with no scores cannot pass


def test_logged_rows_are_well_formed():
    from forecasting import log as flog
    rows = R5.read_log()
    assert rows, "round five's first round is logged"
    for r in rows:
        assert flog.row_errors(r) == []
        assert r["produced_by"] == R5.PRODUCED_BY
        assert {s for s, _ in flog.vintages(r["input_vintages"])} <= set(R5.SERIES)
    assert {r["model"] for r in rows} == {R5.INCUMBENT, R5.CHALLENGER}


def test_make_rows_match_round_four_origin_forecast():
    """Logged numbers = round four's backtest forecast at the same origin: point = exp(median),
    lo80/hi80 = exp(10th/90th percentile), labels T+s; lo95 <= lo80 and hi80 <= hi95."""
    import numpy as np
    from forecasting.competition.data import full_data
    full = full_data()
    T = pd.Period("2024Q3", freq="Q")
    rows, conv = R5.make_rows(full, T, "r", "t", "c", "v")
    assert set(conv) == {R5.INCUMBENT, R5.CHALLENGER}
    got = {(r["model"], r["target"], r["horizon"]): r for r in rows}
    assert len(got) == 2 * 4 * 13
    for model, spec in R5.specs().items():
        ref, _ = R4.origin_forecast(full, T, "expanding", model, spec)
        for _, _, tgt, _, s, period, lf, q10, q90 in ref:
            r = got[(model, tgt, s)]
            assert r["target_period"] == period == str(T + s)
            assert float(r["point"]) == pytest.approx(np.exp(lf), rel=1e-6)
            assert float(r["lo80"]) == pytest.approx(np.exp(q10), rel=1e-6)
            assert float(r["hi80"]) == pytest.approx(np.exp(q90), rel=1e-6)
            assert float(r["lo95"]) <= float(r["lo80"]) and float(r["hi80"]) <= float(r["hi95"])
    # the MASE scale uses levels up to the origin only
    from forecasting.models import mase_scale
    lvl = np.exp(full.q["x_vol"].dropna().loc[:T])
    assert float(got[(R5.INCUMBENT, "FI_EXP_VOL_SA", 1)]["mase_scale"]) == pytest.approx(mase_scale(lvl), rel=1e-6)
    assert float(got[(R5.INCUMBENT, "FI_EXP_VOL_SA", 1)]["last"]) == pytest.approx(lvl.iloc[-1], rel=1e-6)
