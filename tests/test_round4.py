"""Round four (variable screen, settings_r4.toml): spec changes and the acceptance rule."""
import math

from forecasting.competition import round4 as R4


def test_changes_from_the_start_incumbent():
    s = R4.start_spec()
    assert s["p"] == 2 and "fdem_cpb" in s["vars"] and "world_trade" in s["vars"]
    assert "world_trade" not in R4.apply_change(s, {"id": "S0"})["vars"]
    v01 = R4.apply_change(s, {"id": "V01"})["vars"]
    assert "rpx" in v01 and "q_comp" not in v01 and v01.index("rpx") == s["vars"].index("q_comp")
    assert R4.apply_change(s, {"id": "V02"})["vars"][-1] == "energy"


def test_spanned_and_untestable_are_not_run():
    s = R4.apply_change(R4.start_spec(), {"id": "V01"})
    assert R4.apply_change(s, {"id": "V03"}) is None            # cxd = x_p - rpx
    assert R4.apply_change(s, {"id": "V10", "untestable": "starts in 2020"}) is None
    assert R4.apply_change(R4.apply_change(s, {"id": "S0"}), {"id": "S0"}) is None


def test_acceptance_rule():
    cells = {(t, g): 1.0 for t in R4.TARGETS for g in R4.GROUPS}
    ok, info = R4.accept({**cells, ("FI_EXP_VOL_SA", "short"): 0.9, ("FI_EXP_VOL_SA", "medium"): 0.9},
                         ["FI_EXP_VOL_SA"])
    assert ok and info["groups_below_1"] == 2
    ok, _ = R4.accept({**cells, ("FI_EXP_VOL_SA", "short"): 0.9, ("FI_EXP_VOL_SA", "medium"): 0.9,
                       ("FI_IMP_VOL_SA", "nowcast"): 1.06}, ["FI_EXP_VOL_SA"])
    assert not ok                                               # one cell above 1.05
    ok, info = R4.accept({**cells, ("FI_EXP_VOL_SA", "short"): 0.9}, "all")
    assert not ok and math.isclose(info["geo_mean"]["short"], 0.9 ** 0.25)


def test_destination_weights_use_the_year_two_years_back(monkeypatch):
    import pandas as pd
    fake = {y: ({r: (1.0 if r == "e6" else 0.0) + y for r in R4.R.REGIONS}, []) for y in range(2010, 2017)}
    monkeypatch.setattr(R4, "_dest_weights", lambda: fake)
    assert R4.dest_weights(pd.Period("2015Q1", freq="Q"))[0] == fake[2013][0]
    assert R4.dest_weights(pd.Period("2015Q4", freq="Q"))[0] == fake[2013][0]
    assert R4.dest_weights(pd.Period("2016Q1", freq="Q"))[0] == fake[2014][0]
    w, _ = R4.dest_weights(pd.Period("2009Q1", freq="Q"))        # nothing published yet: equal weights
    assert math.isclose(sum(w.values()), 1.0) and len(set(w.values())) == 1


def test_new_variables_ignore_data_after_cutoff(monkeypatch):
    """Every round-four variable at origin T is unchanged when everything published after
    T's cut-off (each series' own release lag) is replaced by noise."""
    import copy
    import numpy as np
    import pandas as pd
    from forecasting.competition.data import cutoff, full_data
    T = pd.Period("2018Q4", freq="Q")
    names = R4.start_spec()["vars"] + ["rpx", "energy", "fdem_dest", "eob", "cvx", "cvm", "price_x", "price_m",
                                       "commod", "metals", "logs", "yed", "cmd", "orders", "turnover_nd",
                                       "cli", "psurv", "fdem_ea", "fdem_rw", "gfcf", "neer", "gas", "exr", "serv"]
    full = full_data()
    for window_start in (None, T - 39):
        a = R4.variables(full, T, window_start, names)
        bad = copy.deepcopy(full)
        rng = np.random.default_rng(7)
        bad.q.loc[bad.q.index > T] = rng.normal(5, 3, size=bad.q.loc[bad.q.index > T].shape)
        for col in bad.m.columns:
            after = bad.m.index > cutoff(T) - 1 - bad.lags[col]
            bad.m.loc[after, col] = rng.normal(5, 3, size=int(after.sum()))
        ex = R4.R.extra_data()
        good_m, good_e = ex["m"].copy(), ex["eurusd"].copy()
        eob, lag = R4._eob_monthly()
        bad_eob = eob.copy()
        bad_eob[bad_eob.index > cutoff(T) - 1 - lag] = 99.0
        dw = R4._dest_weights()
        bad_dw = {y: (({r: 99.0 for r in v[0]}, v[1]) if y + 2 > T.year else v) for y, v in dw.items()}
        monkeypatch.setattr(R4, "_eob_monthly", lambda: (bad_eob, lag))
        orig = R4._monthly_series

        def noisy(sid, items, log, _orig=orig):
            s, lg = _orig(sid, items, log)
            s = s.copy()
            s[s.index > cutoff(T) - 1 - lg] = 99.0
            return s, lg
        monkeypatch.setattr(R4, "_monthly_series", noisy)
        sv, slag = R4._services_raw()
        bad_sv = sv.copy()
        bad_sv[[q.asfreq("M", "end") + slag > cutoff(T) - 1 for q in bad_sv.index]] = 99.0
        monkeypatch.setattr(R4, "_services_raw", lambda: (bad_sv, slag))
        good_y = ex["yed"].copy()
        ex["yed"].loc[ex["yed"].index > T] = 99.0
        monkeypatch.setattr(R4, "_dest_weights", lambda: bad_dw)
        try:
            lagm = cutoff(T) - 1 - full.lags["world_trade"]
            ex["m"].loc[ex["m"].index > lagm] = 99.0
            ex["eurusd"].loc[ex["eurusd"].index > cutoff(T) - 1] = 99.0
            b = R4.variables(bad, T, window_start, names)
        finally:
            ex["m"].loc[:, :] = good_m.to_numpy()
            ex["eurusd"].loc[:] = good_e.to_numpy()
            ex["yed"].loc[:] = good_y.to_numpy()
            monkeypatch.undo()
        pd.testing.assert_frame_equal(a, b)


# --------------------------------------------------------------------- review 2 (F3, F4)
def _sim(shock: float, seed: int = 1):
    import numpy as np
    import pandas as pd
    rng = np.random.default_rng(seed)
    idx = pd.period_range("2000Q1", "2025Q4", freq="Q")
    e = 0.01 * rng.standard_normal((len(idx), 2))
    e[list(idx).index(pd.Period("2020Q2", freq="Q"))] += shock
    z = np.zeros_like(e)
    for t in range(1, len(idx)):
        z[t] = 0.6 * z[t - 1] + e[t]
    return pd.DataFrame(z + 1.0, index=idx, columns=["a", "b"])


def _mean_path(Z, spec):
    from forecasting.competition import round3 as R3
    paths, _ = R3.bvar(Z, Z.index[-1], spec, draws=200)
    return paths.mean(axis=0)


def test_pulse_dummy_absorbs_a_one_quarter_outlier():
    """A one-off shock in 2020Q2: with an impulse dummy for that quarter the forecast is close
    to the forecast from the same data without the shock; without the dummy it is further off."""
    import numpy as np
    base = {"p": 1, "prior": "b1", "no_scaling": True}
    clean = _mean_path(_sim(0.0), base)
    with_pulse = _mean_path(_sim(1.0), {**base, "pulses": ["2020Q2"]})
    without = _mean_path(_sim(1.0), base)
    assert np.abs(with_pulse - clean).max() < np.abs(without - clean).max()


def test_trend_and_pulses_together():
    """Trend and an in-window pulse together (k_extra = 2): the pulse still absorbs the outlier,
    and the trend coefficient stays near zero on trendless data, so the forecast is close to the
    clean trend-only forecast; a pulse outside the window is dropped (same forecast)."""
    import numpy as np
    s = {"p": 1, "prior": "b1", "trend": True, "no_scaling": True}
    clean = _mean_path(_sim(0.0), s)
    both = _mean_path(_sim(1.0), {**s, "pulses": ["2020Q2"]})
    trend_only = _mean_path(_sim(1.0), s)
    assert np.isfinite(both).all()
    assert np.abs(both - clean).max() < np.abs(trend_only - clean).max()
    assert np.allclose(_mean_path(_sim(0.0), {**s, "pulses": ["1990Q1"]}), clean)


def test_spec_matches_reads_all_spec_keys(tmp_path, monkeypatch):
    monkeypatch.setattr(R4, "OUT", tmp_path)
    s = R4.start_spec()
    (tmp_path / "X_expanding.meta.toml").write_text(
        f'[spec]\nvars = {list(s["vars"])!r}\np = 2\nstart = "{s["start"]}"\npulses = []\ntrend = false\n'.replace("'", '"'))
    assert R4.spec_matches("X", "expanding", s)
    assert not R4.spec_matches("X", "expanding", {**s, "p": 4})
    assert not R4.spec_matches("X", "expanding", {**s, "no_scaling": True})
    assert not R4.spec_matches("X", "expanding", {**s, "prior": "plr"})
    assert not R4.spec_matches("X", "expanding", {**s, "vars": s["vars"][:-1]})
    # explicit keys, as backtest() now writes them
    m = (tmp_path / "X_expanding.meta.toml").read_text()
    (tmp_path / "X_expanding.meta.toml").write_text(m + 'no_scaling = true\nprior = "b1"\n')
    assert R4.spec_matches("X", "expanding", {**s, "no_scaling": True})
    assert not R4.spec_matches("X", "expanding", s)


def test_holm_pads_the_family_of_twelve():
    import sys
    sys.path.insert(0, str(R4.ROOT / "scripts"))
    from family_pvalues import holm
    ps = {f"c{i}": 0.004 for i in range(3)}
    adj = R4.holm12(ps, holm)
    assert len(adj) == 12 and all(math.isclose(adj[k], 0.048) for k in ps)   # 12 x 0.004, not 3 x


def test_common_sample_and_holdout_split():
    import pandas as pd
    o = [pd.Period(q, freq="Q") for q in ("2013Q1", "2025Q1")]
    sc = pd.DataFrame([{"model": m, "target": "t", "origin": q, "step": 1, "loss": 1.0}
                       for m in ("A", "B") for q in o])
    sc.loc[(sc["model"] == "B") & (sc["origin"] == o[0]), "loss"] = float("nan")
    c = R4.common(sc)
    assert set(c["origin"]) == {o[1]} and set(c["model"]) == {"A", "B"}
    hold, dec = R4.holdout_split(sc)
    assert set(hold["origin"]) == {o[1]} and set(dec["origin"]) == {o[0]}


def test_final_spec_applies_accepted_changes_in_order(monkeypatch):
    tests = {1: [{"id": "V01"}, {"id": "S0"}], 2: [{"id": "V02"}]}
    monkeypatch.setattr(R4, "block_tests", lambda b: tests[b])
    log = [{"block": 1, "id": "V01", "accepted": True}, {"block": 1, "id": "S0", "accepted": False},
           {"block": 2, "id": "V02", "accepted": True}]
    s = R4.final_spec(log)
    assert "rpx" in s["vars"] and "world_trade" in s["vars"] and s["vars"][-1] == "energy"
    assert R4.accepted_until(log) == ["V01", "V02"] and R4.accepted_until(log, log[2]) == ["V01"]
    assert "FI_WTO_SERV_EXP_Q" in R4.series_ids(["V48"]) and "FI_WTO_SERV_EXP_Q" not in R4.series_ids(["V01"])
