"""Math-based tests for the Finland DSGE (findsge/): accounting identities, long-run
neutrality, likelihood, forecasts, import contents and the no-leakage rule."""
from __future__ import annotations

import dataclasses
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dsge.kalman import kfilter  # noqa: E402
from dsge.linear import NoSolution  # noqa: E402
from findsge import analysis as A  # noqa: E402
from findsge import data as D  # noqa: E402
from findsge import estimate as E  # noqa: E402
from findsge import model as Mo  # noqa: E402
from forecasting.competition import round3 as R3  # noqa: E402

MU = {"c": 0.24, "inv": 0.34, "g": 0.11, "x": 0.38}
SH = {"c": 0.51, "inv": 0.23, "g": 0.23, "x": 0.40}
CAL = {"shares": SH | {"m": sum(SH[k] * MU[k] for k in MU)}, "mu": MU, "alpha": 0.38, "w_e": 0.02}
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
    """Mean and spread of the 6-step forecast against simulated futures that start from
    the filtered state (itself checked against the exact conditional below)."""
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


def test_filtered_state_equals_the_exact_conditional(ss):
    """Mean and covariance of the last state given all data, from the joint normal
    distribution of states and data, with missing entries also in the last quarter."""
    s = dataclasses.replace(ss, P0=ss.R @ ss.Q @ ss.R.T)          # moderate, well-conditioned start
    n, k, TT, rng = len(s.names), len(s.shocks), 6, np.random.default_rng(4)
    # last state and data as linear functions of (initial-state shock, shocks 1..TT)
    M, rows = np.zeros((n, k * (TT + 1))), []
    M[:, :k] = s.R
    for t in range(1, TT + 1):
        M = s.T @ M
        M[:, k * t:k * (t + 1)] += s.R
        rows.append(s.Z @ M)
    V = np.kron(np.eye(TT + 1), s.Q)
    Y = np.array([r @ (np.sqrt(np.diag(V)) * rng.standard_normal(len(V))) for r in rows])
    Y[2, 7], Y[-1, :4] = np.nan, np.nan
    G, y = np.vstack(rows)[~np.isnan(Y.ravel())], Y.ravel()[~np.isnan(Y.ravel())]
    gain = np.linalg.solve(G @ V @ G.T, G @ V @ M.T).T
    a, P = A.filtered_state(s, Y)
    assert np.allclose(a, gain @ y, atol=1e-7)
    assert np.allclose(P, M @ V @ M.T - gain @ G @ V @ M.T, atol=1e-8)


@pytest.mark.slow
def test_forecast_bands_hold_their_nominal_share(ss):
    """80% bands of every target must hold about 80% of outcomes simulated by the model."""
    rng, n, N, H = np.random.default_rng(8), 30, 200, 6
    C0 = np.linalg.cholesky(ss.P0 + 1e-14 * np.eye(len(ss.names)))
    LQ, targets, hits = np.linalg.cholesky(ss.Q), ("x", "m", "px", "pm", "y"), {}
    for _ in range(N):
        state, Y = C0 @ rng.standard_normal(len(ss.names)), []
        for _ in range(n + H):
            state = ss.T @ state + ss.R @ (LQ @ rng.standard_normal(len(LQ)))
            Y.append(ss.Z @ state)
        Y = np.array(Y)
        f = A.forecast(ss, _Post(Y[:n], 0.002), H, targets)
        path = 1.0 + np.cumsum(Y[n:] + 0.002, axis=0)
        for r in f[f["step"].isin([1, H])].itertuples():
            hits.setdefault((r.var, r.step), []).append(r.q10 <= path[r.step - 1, list(D.OBS).index(r.var)] <= r.q90)
    lo, hi = stats.binom(N, 0.8).ppf([1e-4, 1 - 1e-4])
    assert len(hits) == 10 and all(lo <= sum(h) <= hi for h in hits.values()), {k: np.mean(h) for k, h in hits.items()}


def test_euro_slope_known_answer(monkeypatch):
    """Finland's effective rate moves 0.4 times as much as the euro's, plus a drift."""
    from findsge import data as Rp
    months = pd.period_range("2010-01", "2020-12", freq="M")
    ea = np.repeat(np.random.default_rng(2).standard_normal(len(months) // 3).cumsum() * 0.01, 3)
    fi = 0.4 * ea + 0.001 * np.repeat(np.arange(len(months) // 3), 3)

    def load(sid):
        area, x = ("FI", fi) if sid == "FI_BIS_EER_M" else ("XM", ea)
        return pd.DataFrame({"period": months.astype(str), "REF_AREA": area, "EER_TYPE": "N",
                             "EER_BASKET": "B", "value": 100 * np.exp(x)})
    monkeypatch.setattr(Rp.datalayer, "load", load)
    assert Rp.euro_to_finland(pd.Period("2020Q4", "Q")) == pytest.approx(0.4, abs=1e-9)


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


def test_data_transforms():
    """Signs and units of the constructed series."""
    T = pd.Period("2019Q4", "Q")
    lv, base = D.levels_at(T), D.DD.levels_at(T)
    # euro price of foreign goods = partners' price converted at Finland's effective rate
    for k in ("pcx", "pmx", "pe"):
        assert np.allclose((lv[f"{k}_f"] + lv["s"]).dropna(), (base[f"{k}_usd"] - base["e"]).loc[lv[f"{k}_f"].dropna().index])
    # s up = weaker euro, so it falls when a euro buys more dollars; in 2014Q2-2015Q2 the euro fell
    assert np.corrcoef(pd.concat([lv["s"].diff(), base["e"].diff()], axis=1).dropna().T)[0, 1] < -0.5
    assert lv["s"]["2015Q2"] > lv["s"]["2014Q2"]
    # the raw index, by hand, for one quarter: minus the log of its three-month mean of logs
    d = D.datalayer.load("FI_BIS_EER_M")
    d = d[(d["EER_TYPE"] == "N") & (d["EER_BASKET"] == "B")]
    v = d[[str(D.CD._month(p)) in ("2015-04", "2015-05", "2015-06") for p in d["period"]]]["value"]
    assert len(v) == 3 and lv["s"]["2015Q2"] == pytest.approx(-np.log(v.astype(float)).mean())
    # pay per hour: million euros over thousand hours, i.e. thousand euros an hour
    assert 20 < 1000 * np.exp(lv["w"]["2015Q2"]) < 45
    # the wage bill implied by employees' hours is below what all hours would give
    assert np.exp(lv["n"]["2015Q2"]) * 1000 / 5.5e6 == pytest.approx(180, abs=40)      # hours per head a quarter


def test_no_leakage_from_after_the_origin(monkeypatch):
    """Changing every value the origin could not have seen must not change its data."""
    T = pd.Period("2016Q2", "Q")
    base = D.dataset(T)
    load = D.datalayer.load
    full = D.CD.full_data()
    cpb_last = D.CD.cutoff(T) - 1 - R3._lag_of(full)

    def poisoned(sid, *a, **k):
        d = load(sid, *a, **k).copy()
        per = d["period"].astype(str).str.replace("-Q", "Q").str.replace("Q", "-Q")
        if sid in ("FI_BIS_EER_M",):
            late = d["period"].astype(str) > "2016-07"       # cut-off August, one month's release lag
        elif sid in ("FI_QNA_DEMAND_Q", "FI_QNA_EXP_Q", "FI_QNA_IMP_Q", "FI_EUROSTAT_NAQ_GDP_Q",
                     "FI_EUROSTAT_NAQ_EMP_Q", "RATES_EUROSTAT_3M_Q"):
            late = per > "2016-Q2"
        elif sid.startswith("FI_NAIO_IOT") or sid == "FI_NAIO_USE_BP_TOTAL_A":
            late = d["period"].astype(int) > 2013
        elif sid == "WORLD_CPB_WTM_M":
            late = pd.Series([D.CD._month(p) > cpb_last for p in d["period"]], index=d.index)
        elif sid == "EA_EUROSTAT_EURUSD_M":
            late = pd.Series([D.CD._month(p) >= D.CD.cutoff(T) for p in d["period"]], index=d.index)
        elif sid == "BIS_EER_WEIGHTS_BROAD":                       # periods like 2014_2016
            late = d["period"].astype(str).str.split("_").str[1].astype(int) + R3.BIS_PUBLICATION_LAG > T.year
        else:
            return d
        assert late.any()
        d.loc[late, "value"] = d.loc[late, "value"] * 7 + 1
        return d
    monkeypatch.setattr(D.datalayer, "load", poisoned)
    D.CD.full_data.cache_clear()                      # rebuild the competition's data from the
    R3.extra_data.cache_clear()                       # poisoned files too
    try:
        assert D.CD.full_data().q["x_vol"].iloc[-1] != full.q["x_vol"].iloc[-1]
        again = D.dataset(T)
    finally:
        D.CD.full_data.cache_clear()
        R3.extra_data.cache_clear()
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
    sc = A.scenarios(0.5)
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


def test_no_calibration_before_the_first_table_is_published():
    assert D.io_year(pd.Period("2013Q1", "Q")) == "2010"
    with pytest.raises(ValueError, match="no input-output table"):
        D.io_year(pd.Period("2012Q4", "Q"))


class _Gauss:
    """Stand-in posterior with a known answer: normal with mean m and covariance C."""
    def __init__(self, m, C):
        self.m, self.P = m, np.linalg.inv(C)

    def logpost_u(self, u):
        d = np.asarray(u) - self.m
        return -0.5 * d @ self.P @ d


def test_sampler_recovers_a_known_distribution():
    m, C = np.array([0.5, -1.0]), np.array([[1.0, 0.6], [0.6, 2.0]])
    kept, acc = E.rwmh(_Gauss(m, C), m, np.linalg.cholesky(C) * 1.7, 60000, 1, thin=10)
    assert 0.2 < acc < 0.5
    assert np.allclose(kept.mean(axis=0), m, atol=0.08)
    assert np.allclose(np.cov(kept.T), C, atol=0.15)


def test_mode_and_curvature_of_a_known_distribution():
    k = len(Mo.NAMES)
    m, sd = np.linspace(-1, 1, k), np.linspace(0.5, 2, k)
    post = _Gauss(m, np.diag(sd ** 2))
    th, lp = E.mode(post)
    assert np.allclose(E.to_u(th), m, atol=0.02) and lp == pytest.approx(0, abs=1e-3)
    assert np.allclose(E.hessian_u(post, E.from_u(m)), np.diag(sd ** -2), atol=1e-6)


class _Subset:
    """A Posterior in which only the parameters `free` matter; the others stay at `u0`
    (a unit normal keeps the search from moving them). Repeated points are remembered."""
    def __init__(self, post, u0, free):
        self.post, self.u0, self.free, self.seen = post, u0, free, {}
        self.rest = np.setdiff1d(np.arange(len(u0)), free)

    def logpost_u(self, u):
        key = tuple(u[self.free])
        if key not in self.seen:
            full = self.u0.copy()
            full[self.free] = key
            self.seen[key] = self.post.logpost_u(full)
        return self.seen[key] - 0.5 * np.sum((u - self.u0)[self.rest] ** 2)


@pytest.mark.slow
def test_estimation_recovers_parameters_from_simulated_data():
    """Simulate the model at the estimated Finnish parameters and estimate the main
    behavioural ones by maximum likelihood on the simulated data, from a distant start.
    Over three samples, 80% intervals must hold the truth at about their nominal rate and
    the likelihood ratio against the truth must look like a chi-squared variable. The
    samples start 512 quarters in, as the filter's initial state covariance assumes."""
    true = np.load(ROOT / "findsge" / "output" / "posterior_2026Q3.npz")["mode"]
    u0 = E.to_u(true)
    free = np.array([Mo.NAMES.index(k) for k in ("s_r", "xi_p", "xi_w", "eta_x", "xi_x", "phi_x", "xi_m",
                                                 "phi_m", "xi_r", "theta_e", "rho_e")])
    s = Mo.state_space(Mo.unpack(true), CAL, FV)
    start = true.copy()
    start[free] = E.start_point()[free]
    L, z, lr = np.linalg.cholesky(s.Q), [], 0.0
    for seed in (1, 2, 3):
        rng, state, Y = np.random.default_rng(seed), np.zeros(len(s.names)), []
        for _ in range(712):
            state = s.T @ state + s.R @ (L @ rng.standard_normal(len(L)))
            Y.append(s.Z @ state)
        post = object.__new__(E.Posterior)
        post.ds, post.obs_names = type("DS", (), {"calib": CAL})(), list(D.OBS)
        post.Y, post.fv = np.array(Y)[512:], FV
        post.logpost_u = lambda u, post=post: post.loglik(E.from_u(u))      # likelihood only
        sub = _Subset(post, u0, free)
        th, ll = E.mode(sub, start)
        sd = np.sqrt(np.diag(np.linalg.inv(E.hessian_u(sub, th))))
        z += list(((u0 - E.to_u(th)) / sd)[free])
        lr += 2 * (ll - sub.logpost_u(u0))
    assert 0 <= lr < stats.chi2(33).ppf(0.999)
    assert np.sum(np.abs(z) < A.Z10) >= stats.binom(33, 0.8).ppf(0.001), np.round(z, 1)


def test_backtest_keeps_the_better_of_two_modes(monkeypatch):
    seen = []

    def fake(post, start):
        seen.append(start[Mo.NAMES.index("rho_qm")])
        return start, seen[-1]                         # the slow start is the better mode here
    monkeypatch.setattr(E, "mode", fake)
    th, lp = E.best_mode(None)
    assert len(set(seen)) == 2 and lp == max(seen) == th[Mo.NAMES.index("rho_qm")]
    seen.clear()
    E.best_mode(None, eta_x=2.5, rho_qm=0.4)           # named starting values win over both starts
    assert seen == [0.4, 0.4]


# ------------------------------------------------ energy prices, parameter uncertainty, sampler, release checks
def test_energy_reaches_consumers_gradually_and_in_proportion_to_their_fuel(ss):
    """A lasting energy price rise of 1%: the consumer energy price closes a share 1 - rho_e
    of the gap each quarter, and enters consumer prices with the fuel share."""
    d, p = _path(ss, 80, pe_f=0.01 * np.ones(80)), Mo.unpack(E.prior_mean())
    assert np.allclose(d["pen"], 0.01 * (1 - p["rho_e"] ** np.arange(1, 81)), atol=1e-12)
    rest = (1 - MU["c"]) * d["ph"] + (MU["c"] - CAL["w_e"]) * d["pmr"]
    assert np.allclose(d["pc"] - rest, CAL["w_e"] * d["pen"], atol=1e-12)
    # energy reaches consumers only there: import prices rise, the shop price of other imports does not
    assert (d["pm"] > 1e-4).all() and np.abs(d["pmr"]).max() < 1e-12
    # with sticky domestic prices and wages the direct effect dominates in the first year
    sticky = Mo.state_space(p | {"xi_p": 0.93, "xi_w": 0.96}, CAL, FV)
    assert (_path(sticky, 4, pe_f=0.01 * np.ones(4))["pc"] > 0).all()


def test_fuel_share_is_read_from_the_use_table(monkeypatch):
    rows = [("2023", "P3_S14", "CPA_C19", 4.0), ("2023", "P3_S15", "CPA_C19", 0.0), ("2023", "P3_S14", "CPA_TOTAL", 90.0),
            ("2023", "P3_S15", "CPA_TOTAL", 10.0), ("2023", "P6", "CPA_C19", 50.0), ("2022", "P3_S14", "CPA_C19", 9.0)]
    monkeypatch.setattr(D.datalayer, "load", lambda sid: pd.DataFrame(rows, columns=["period", "ind_use", "prd_ava", "value"]))
    assert D.fuel_share("2023") == pytest.approx(0.04)


def test_fuel_share_must_fit_inside_the_import_content():
    nominal, content = {"c": 0.5, "inv": 0.2, "g": 0.2, "x": 0.4, "m": 0.3}, {"c": 0.2, "inv": 0.3, "g": 0.1, "x": 0.3}
    assert D.close_accounts(nominal, content, 0.02, 0.6, 2023)["alpha"] == pytest.approx(0.4)
    with pytest.raises(ValueError, match="fuel share"):
        D.close_accounts(nominal, content, 0.9, 0.6, 2023)


def test_mixture_quantile_known_answers():
    one = A.mixture_quantile(np.array([[2.0]]), np.array([[3.0]]), 0.9)
    assert one[0] == pytest.approx(2 + 3 * stats.norm.ppf(0.9))
    m, sd = np.array([-1.0, 4.0]), np.array([0.5, 2.0])
    q = A.mixture_quantile(m[:, None], sd[:, None], 0.1)[0]
    assert stats.norm.cdf((q - m) / sd).mean() == pytest.approx(0.1)


def test_forecast_over_draws_is_wider_than_its_parts(ss):
    """Identical draws give the single-parameter bands; draws that disagree widen them."""
    rng = np.random.default_rng(6)
    post = _Post(rng.standard_normal((40, len(D.OBS))) * 0.01, 0.002)
    single, same = A.forecast(ss, post, 4), A.forecast([ss, ss], post, 4)
    assert np.allclose(single[["log_forecast", "q10", "q90"]], same[["log_forecast", "q10", "q90"]], atol=1e-9)
    other = Mo.state_space(Mo.unpack(E.prior_mean()) | {"eta_x": 3.0, "rho_zx": 0.3}, CAL, FV)
    mix, alone = A.forecast([ss, other], post, 4), A.forecast(other, post, 4)
    mean = (single["q90"] - single["q10"] + alone["q90"] - alone["q10"]).sum() / 2
    assert (mix["q90"] - mix["q10"]).sum() > mean


def test_effective_draws_of_an_autoregression():
    """An AR(1) chain with coefficient r is worth n (1 - r) / (1 + r) independent draws."""
    rng, r, n = np.random.default_rng(0), 0.8, 20000
    e = rng.standard_normal((4, n, 1))
    x = np.zeros_like(e)
    for t in range(1, n):
        x[:, t] = r * x[:, t - 1] + e[:, t]
    assert E.effective_draws(x)[0] == pytest.approx(4 * n * (1 - r) / (1 + r), rel=0.1)
    assert E.effective_draws(e)[0] == pytest.approx(4 * n, rel=0.05)


def test_normal_draws_have_the_inverse_curvature():
    k = len(Mo.NAMES)
    sd = np.linspace(0.3, 1.0, k)
    u = np.array([E.to_u(t) for t in E.normal_draws(_Gauss(np.zeros(k), np.diag(sd ** 2)), E.from_u(np.zeros(k)), 4000, 1)[0]])
    assert np.allclose(u.std(axis=0), sd, rtol=0.08) and np.allclose(u.mean(axis=0), 0, atol=0.08)
    flat_sd = np.where(np.arange(k) < 2, 10.0, 1.0)      # curvature 0.01, below the floor
    assert E.normal_draws(_Gauss(np.zeros(k), np.diag(flat_sd ** 2)), E.from_u(np.zeros(k)), 5, 1)[1] == 2


class _SmallPosterior(_Gauss):
    """Takes the place of Posterior in the sampler's worker processes."""
    def __init__(self, ds):
        k = len(Mo.NAMES)
        super().__init__(np.zeros(k), np.diag(np.linspace(0.2, 1.0, k) ** 2))


def test_sample_runs_all_stages_and_recovers_the_spread(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    monkeypatch.setattr(E, "Posterior", _SmallPosterior)
    monkeypatch.setattr(E, "ProcessPoolExecutor", ThreadPoolExecutor)
    k = len(Mo.NAMES)
    r = E.sample(None, E.from_u(np.zeros(k)), E.Sampler(seed=1, pilot=300, learn=8000, draws=20000, burn=2000, thin=10))
    assert r["draws"].shape == (4, 1800, k) and r["rhat"].max() < 1.1 and (r["ess"] > 50).all()
    u = np.array([E.to_u(t) for t in r["draws"].reshape(-1, k)])
    assert np.allclose(u.std(axis=0), np.linspace(0.2, 1.0, k), rtol=0.25)


def test_real_rigidity_only_flattens_the_price_and_wage_curves():
    """At rigidity r the model equals one whose Calvo slopes are r times as large."""
    p, r = Mo.unpack(E.prior_mean()), 0.25
    be = Mo.FIXED["beta"]
    rigid = Mo.state_space(p, CAL | {"fixed": {"rigidity": r}}, FV)
    from scipy.optimize import brentq
    stiff = {k: brentq(lambda x: Mo.calvo(x, be) - r * Mo.calvo(p[k], be), 0.01, 0.999) for k in ("xi_p", "xi_w")}
    assert np.allclose(rigid.T, Mo.state_space(p | stiff, CAL, FV).T, atol=1e-8)


def test_fixed_parameter_stays_and_prior_quantiles():
    from findsge import sensitivity as Sn
    k = len(Mo.NAMES)
    j = Mo.NAMES.index("eta_x")
    m = np.linspace(-1, 1, k)
    f = Sn.Fixed(_Gauss(m, np.eye(k)), "eta_x", 2.0)
    th, _ = E.mode(f)
    u = E.to_u(th)
    assert th[j] == pytest.approx(2.0, rel=0.02)
    assert np.allclose(np.delete(u, j), np.delete(m, j), atol=0.02)
    q = [Sn.prior_quantile("eta_x", x) for x in (0.05, 0.95)]
    assert stats.gamma.cdf(q, (1.5 / 0.2) ** 2, scale=0.2 ** 2 / 1.5) == pytest.approx([0.05, 0.95])


def test_stale_check_notices_packages_and_settings(tmp_path, monkeypatch):
    from findsge import meta
    assert "forecasting/competition/settings_r3.toml" in meta.CODE
    f = tmp_path / "p.meta.toml"
    meta.write_meta(f, meta.fingerprint("2026Q3"))
    monkeypatch.setattr(meta, "version", lambda p: "0.0")
    with pytest.raises(SystemExit, match="packages"):
        meta.check(f, "2026Q3")


def test_code_changed_during_a_run_is_refused(tmp_path):
    from findsge import meta
    before = meta.fingerprint("backtest")
    meta.write_checked(tmp_path / "ok.toml", before, {"n_origins": 1})
    assert meta.check(tmp_path / "ok.toml", "backtest")["n_origins"] == 1
    with pytest.raises(SystemExit, match="changed during the run"):
        meta.write_checked(tmp_path / "no.toml", before | {"code_sha256": "0"}, {})
    assert not (tmp_path / "no.toml").exists()
