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


def test_destination_weights_are_lagged_and_sum_to_one():
    import pandas as pd
    w, _ = R4.dest_weights(pd.Period("2015Q1", freq="Q"))
    assert math.isclose(sum(w.values()), 1.0)
    assert max(y for y in R4._dest_weights() if y + 2 <= 2015) == 2013
