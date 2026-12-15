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
