"""Math-based tests for the Finland DSGE (findsge/): accounting identities, long-run
neutrality, likelihood, forecasts, import contents and the no-leakage rule."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dsge.kalman import kfilter  # noqa: E402
from dsge.linear import NoSolution  # noqa: E402
from findsge import analysis as A  # noqa: E402
from findsge import data as D  # noqa: E402
from findsge import estimate as E  # noqa: E402
from findsge import model as Mo  # noqa: E402

MU = {"c": 0.24, "inv": 0.34, "g": 0.11, "x": 0.38}
SH = {"c": 0.51, "inv": 0.23, "g": 0.23, "x": 0.40}
CAL = {"shares": SH | {"m": sum(SH[k] * MU[k] for k in MU)}, "mu": MU, "alpha": 0.38}
SH_SUM = sum(SH.values()) - CAL["shares"]["m"]
CAL["shares"] = {k: v / SH_SUM for k, v in CAL["shares"].items()}      # shares sum to one
FV = Mo.Foreign(A=np.diag([0.3, 0.3, 0.3, 0.2, 0.2, 0.95]), S=np.diag([4e-4, 1e-4, 1e-4, 1e-2, 1e-4, 1e-6]))


@pytest.fixture(scope="module")
def ss():
    return Mo.state_space(Mo.unpack(E.prior_mean()), CAL, FV)


def test_gdp_from_spending_equals_domestic_output(ss):
    """Expenditure GDP (c + i + g + x - m) must equal what domestic firms produce, for
    every shock: the import and domestic demand equations add up to the same total."""
    y, yh = ss.names.index("y"), ss.names.index("yh")
    assert np.allclose(ss.R[y], ss.R[yh], atol=1e-10)
    assert np.allclose(ss.T[y], ss.T[yh], atol=1e-10)


def test_solution_satisfies_every_equation():
    p = Mo.unpack(E.prior_mean())
    sy = Mo.build(p, CAL, FV)
    T, R = sy.solve()
    # equations proper hold for y(t) = T y(t-1) + R e(t); expectation rows define E:v
    n_eq = len(sy.names) - sy.Pi.shape[1]
    assert np.allclose((sy.G0 @ T - sy.G1)[:n_eq], 0, atol=1e-7)
    assert np.allclose((sy.G0 @ R - sy.Psi)[:n_eq], 0, atol=1e-7)
    for k, nm in enumerate(sy.names):
        if nm.startswith("E:"):               # E_t v(t+1) must equal the model's own forecast
            assert np.allclose(T[k], (T @ T)[sy.names.index(nm[2:])], atol=1e-7)
            assert np.allclose(R[k], (T @ R)[sy.names.index(nm[2:])], atol=1e-7)


def _path(ss, H, **paths):
    return A.run_scenario(ss, A.foreign_scenario("t", "", H, **paths), H)


def test_lasting_euro_fall_is_neutral_in_the_long_run(ss):
    """A lasting depreciation raises every price and the wage one for one and leaves
    volumes unchanged in the end; on the way it raises exports and output."""
    d = _path(ss, 2500, s=0.01 * np.ones(2500))
    end = d.iloc[-1]
    for v in ("ph", "pc", "w", "px", "pm", "pmr", "pinv"):
        assert end[v] == pytest.approx(0.01, abs=2e-4), v
    for v in ("y", "x", "m", "c", "inv", "n", "k"):
        assert end[v] == pytest.approx(0.0, abs=2e-4), v
    assert d["x"].iloc[2] > 0 and d["y"].iloc[2] > 0


def test_weak_world_demand_lowers_prices_and_restores_competitiveness(ss):
    """The mechanism of Tatu's script: less foreign demand, lower domestic prices, more
    competitive exports, so part of the output loss is recovered."""
    d = _path(ss, 400, ystar=-0.01 * np.ones(400))
    assert d["ph"].iloc[40] < 0 and d["q"].iloc[40] > 0
    assert d["y"].iloc[-1] > 0.75 * d["y"].min()         # at least a quarter is recovered


def test_foreign_debt_is_stationary(ss):
    d = A.irf(ss, "e_x", 0.01, 3000)
    assert abs(d["bf"].iloc[-1]) < 0.05 * d["bf"].abs().max()


def test_model_has_exactly_the_exogenous_unit_roots(ss):
    r = np.sort(np.abs(np.linalg.eigvals(ss.T)))[::-1]
    assert np.sum(r > 1 - 1e-7) == 6 and r[0] < 1 + 1e-6    # five foreign levels, productivity


def test_zero_debt_premium_adds_a_unit_root():
    s0 = Mo.state_space(Mo.unpack(E.prior_mean()), CAL | {"fixed": {"psi": 0.0}}, FV)
    r = np.abs(np.linalg.eigvals(s0.T))
    assert np.sum(r > 1 - 1e-6) == 7      # without the premium foreign debt never returns


def test_calvo_slope_limits():
    assert Mo.calvo(0.5, 1.0) == pytest.approx(0.5)
    assert Mo.calvo(0.9, 0.998) == pytest.approx(0.1 * (1 - 0.8982) / 0.9)


def test_pass_through_is_gradual_and_complete_later(ss):
    p = Mo.unpack(E.prior_mean()) | {"xi_m": 0.9, "phi_m": 0.2, "theta_e": 0.05}
    s = Mo.state_space(p, CAL, FV)
    pm = _path(s, 200, s=0.01 * np.ones(200))["pm"]
    # energy and the world-price share move at once; sticky importers add a little
    assert 0.0024 < pm.iloc[0] < 0.004
    assert (pm.diff().dropna() > -1e-9).all() and pm.iloc[-1] == pytest.approx(0.01, abs=1e-4)


def test_fast_likelihood_equals_textbook_filter(ss):
    rng = np.random.default_rng(3)
    Y = rng.standard_normal((40, len(D.OBS))) * 0.01
    Y[5] = np.nan
    Y[9, 6:] = np.nan
    Y[-1, :4] = np.nan
    ref = kfilter(ss.T, ss.R, ss.Q, ss.Z, ss.H, Y, ss.P0, burn=4).loglik
    # tolerance set by the reference: it carries 86 states, six of them near-diffuse
    assert E.loglik_lagged(*ss.lagged(), ss.Q, Y, 4) == pytest.approx(ref, rel=1e-6)


class _Post:
    """Just enough of a Posterior for the forecast function."""
    def __init__(self, Y, means):
        idx = pd.period_range("2010Q1", periods=len(Y), freq="Q")
        self.Y = Y
        self.ds = type("DS", (), {"levels": pd.DataFrame(1.0, index=idx, columns=D.OBS),
                                  "means": pd.Series(means, index=D.OBS)})()


def test_forecast_matches_missing_data_filter(ss):
    """Mean and variance of the h-step forecast, computed independently: append h rows
    with only the target seen in none of them and cumulate the filter's predictions."""
    rng = np.random.default_rng(5)
    e = rng.standard_normal((60, len(ss.shocks))) * np.sqrt(np.diag(ss.Q))
    s, Y = np.zeros(len(ss.names)), []
    for t in range(60):
        s = ss.T @ s + ss.R @ e[t]
        Y.append(ss.Z @ s)
    Y = np.array(Y)
    f = A.forecast(ss, _Post(Y, 0.002), 6)
    a, P = A.filtered_state(ss, Y)
    draws = rng.multivariate_normal(a, P + 1e-14 * np.eye(len(a)), size=4000, method="eigh")
    k = list(D.OBS).index("x")
    cum, st = np.zeros(4000), draws
    for h in range(1, 7):
        sh = rng.standard_normal((4000, len(ss.shocks))) * np.sqrt(np.diag(ss.Q))
        st = st @ ss.T.T + sh @ ss.R.T
        cum += st @ ss.Z[k]
    r = f[(f["var"] == "x") & (f["step"] == 6)].iloc[0]
    sd = (r.q90 - r.q10) / 2 / A.Z10
    assert r.log_forecast == pytest.approx(1.0 + 6 * 0.002 + cum.mean(), abs=4 * sd / np.sqrt(4000))
    assert sd == pytest.approx(cum.std(), rel=0.06)


def test_leontief_content_two_industries_by_hand():
    # industry 1 needs 0.5 of good 2 per unit; industry 2 needs 0.2 imports per unit.
    Ad, am = np.array([[0.0, 0.0], [0.5, 0.0]]), np.array([0.0, 0.2])
    # 100 of good 1: 50 of good 2, hence 10 of imports; plus 25 bought directly abroad
    assert D.leontief_content(Ad, am, np.array([100.0, 0.0]), 25.0) == pytest.approx(35 / 125)


def test_import_contents_add_up_to_the_import_share():
    c = D.calibration(pd.Period("2020Q4", "Q"), D.START)
    assert sum(c["shares"][k] * c["mu"][k] for k in c["mu"]) == pytest.approx(c["shares"]["m"])
    assert c["io_year"] == 2017                       # three-year publication lag
    assert all(0 < v < 1 for v in c["mu_raw"].values()) and 0.2 < c["alpha"] < 0.6


def test_no_leakage_from_after_the_origin(monkeypatch):
    """Changing every value the origin could not have seen must not change its data."""
    T = pd.Period("2016Q2", "Q")
    base = D.dataset(T)
    load = D.datalayer.load
    full = D.CD.full_data()

    def poisoned(sid, *a, **k):
        d = load(sid, *a, **k).copy()
        per = d["period"].astype(str).str.replace("-Q", "Q").str.replace("Q", "-Q")
        if sid in ("FI_BIS_EER_M",):
            late = d["period"].astype(str) > "2016-07"       # cut-off August, one month's release lag
        elif sid in ("FI_QNA_DEMAND_Q", "FI_QNA_EXP_Q", "FI_QNA_IMP_Q", "FI_EUROSTAT_NAQ_GDP_Q",
                     "FI_EUROSTAT_NAQ_EMP_Q", "RATES_EUROSTAT_3M_Q"):
            late = per > "2016-Q2"
        elif sid.startswith("FI_NAIO_IOT"):
            late = d["period"].astype(int) > 2013
        else:
            return d
        d.loc[late, "value"] = d.loc[late, "value"] * 7 + 1
        return d
    monkeypatch.setattr(D.datalayer, "load", poisoned)
    monkeypatch.setattr(D.CD, "full_data", lambda: full)
    again = D.dataset(T)
    pd.testing.assert_frame_equal(base.obs, again.obs)
    assert base.calib == again.calib
    assert base.obs.index[-1] == T


def test_split_rhat_flags_chains_that_disagree():
    rng = np.random.default_rng(0)
    same = rng.standard_normal((4, 2000, 2))
    assert (E.split_rhat(same) < 1.01).all()
    same[0, :, 1] += 3
    assert E.split_rhat(same)[1] > 1.2


def test_transform_roundtrip_and_priors():
    th = E.prior_mean()
    assert np.allclose(E.from_u(E.to_u(th)), th)
    assert np.isfinite(E.log_prior(th))
    assert all(P[4] < P[2] < P[5] for P in Mo.PARAMS)
    bad = th.copy()
    bad[0] = 1.5
    assert E.log_prior(bad) == -np.inf
    h = 1e-6                                          # Jacobian against a numerical derivative
    u = E.to_u(th)
    num = np.sum(np.log((E.from_u(u + h) - E.from_u(u - h)) / (2 * h)))
    assert E._logjac(u) == pytest.approx(num, rel=1e-5)


def test_unsolvable_parameters_get_zero_posterior(monkeypatch):
    def fail(*a, **k):
        raise NoSolution("x")
    monkeypatch.setattr(Mo, "state_space", fail)
    po = E.Posterior.__new__(E.Posterior)
    po.ds, po.obs_names, po.Y, po.fv = type("D", (), {"calib": CAL})(), list(D.OBS), np.zeros((5, 17)), FV
    assert po.logpost(E.prior_mean()) == -np.inf


def test_variance_shares_sum_to_the_non_noise_part(ss):
    v = A.variance_shares(ss, "x", 8)
    assert v.sum() == pytest.approx(1.0) and v["export_share"] > 0


def test_foreign_scenario_holds_its_path_and_the_others(ss):
    path = 0.01 * 0.8 ** np.arange(12)
    d = _path(ss, 12, pe_f=path)
    assert np.allclose(d["pe_f"], path, atol=1e-12)
    for v in ("ystar", "pcx_f", "pmx_f", "s", "i"):
        assert np.allclose(d[v], 0, atol=1e-10)
    with pytest.raises(KeyError):
        A.foreign_scenario("t", "", 12, euro=path)


def test_report_scenario_sizes(ss):
    from findsge import report_2026Q3 as Rp
    sc = Rp.scenarios(0.5)
    d = sc["government_plus1gdp"](ss, CAL["shares"])
    assert d["g"].iloc[0] * CAL["shares"]["g"] == pytest.approx(0.01)
    assert sc["export_share_minus5"](ss, CAL["shares"])["x"].iloc[0] == pytest.approx(np.log(0.95))
    e = sc["euro_minus10"](ss, CAL["shares"])
    assert np.allclose(e["s"], 0.5 * np.log(1 / 0.9))


def test_stale_estimates_are_refused(tmp_path):
    from findsge import meta
    f = tmp_path / "p.meta.toml"
    now = meta.fingerprint("2026Q3")
    meta.write_meta(f, now | {"n": 3})
    assert meta.check(f, "2026Q3")["n"] == 3
    meta.write_meta(f, now | {"code_sha256": "0"})
    with pytest.raises(SystemExit):
        meta.check(f, "2026Q3")


def test_note_numbers_come_from_results():
    from findsge.write_note import fill
    assert fill("a {{x.y:1}} b {{z:0}}", {"findsge.x.y": {"value": -0.04}, "findsge.z": {"value": 2.6}}) == "a 0.0 b 3"
    with pytest.raises(KeyError):
        fill("{{missing:1}}", {})
