"""Math-based tests for the trade DSGE (dsge/): solver, filter, smoother, model identities,
long-run homogeneity, scenario engine and the no-leakage rule for its data."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dsge import analysis as A  # noqa: E402
from dsge import estimate as E  # noqa: E402
from dsge import model as Mo  # noqa: E402
from dsge.kalman import kfilter, smooth  # noqa: E402
from dsge.linear import Builder, NoSolution  # noqa: E402

CAL = {"shares": {"c": 0.5, "inv": 0.22, "g": 0.23, "x": 0.4, "m": 0.38}, "beta": 0.99,
       "alpha_m": 0.3, "alpha_N": 0.1, "sX": 0.5, "sT": 0.6, "lambda": 0.7, "omega_c": 0.12,
       "w_fin": {"c": 0.45, "g": 0.03, "inv": 0.34, "x": 0.18}}
FV = Mo.Foreign(A=np.diag([0.3, 0.2, 0.2, 0.3, 0.2, 0.9]), S=np.diag([1e-4] * 5 + [1e-6]))
OBS = ["ystar", "pcx_usd", "pmx_usd", "pe_usd", "e", "i", "x", "m", "px", "pm", "c", "inv",
       "g", "y", "pc", "w"]


def prior_ss():
    return Mo.state_space(Mo.unpack(E.prior_mean()), CAL, FV, OBS)


# ----------------------------------------------------------------- solver

def test_gensys_matches_analytic_nkpc():
    # x(t) = rho x(t-1) + e(t);  pi(t) = beta E pi(t+1) + kappa x(t)  =>  pi = kappa/(1-beta rho) x
    rho, beta, kap = 0.8, 0.99, 0.1
    b = Builder(); b.var("x", "pi"); b.shock("e")
    b.eq("x", {"x": 1}, {"x": -rho}, shocks={"e": -1})
    b.eq("pi", {"pi": 1, "x": -kap}, lead={"pi": -beta})
    T, R = b.build().solve()
    assert R[1, 0] == pytest.approx(kap / (1 - beta * rho), rel=1e-10)
    assert T[1, 0] == pytest.approx(rho * kap / (1 - beta * rho), rel=1e-10)
    assert T[0, 0] == pytest.approx(rho)


def test_gensys_allows_unit_root():
    b = Builder(); b.var("w"); b.shock("u")
    b.eq("w", {"w": 1}, {"w": -1}, shocks={"u": -1})
    T, R = b.build().solve()
    assert T[0, 0] == pytest.approx(1.0) and R[0, 0] == pytest.approx(1.0)


def test_gensys_rejects_indeterminacy():
    # x(t) = 2 E x(t+1) + e(t): every bounded path solves it
    b = Builder(); b.var("x"); b.shock("e")
    b.eq("x", {"x": 1}, lead={"x": -2.0}, shocks={"e": -1})
    with pytest.raises(NoSolution):
        b.build().solve()


def test_gensys_rejects_explosive_only_solution():
    # x(t) = 0.5 E x(t+1) + e(t) has the unique stable solution x = e; x(t) = 1.5 x(t-1)
    # with no forward term has no stable solution but gensys accepts backward roots only
    # inside div, so a purely backward explosive equation must fail
    b = Builder(); b.var("x"); b.shock("e")
    b.eq("x", {"x": 1}, lead={"x": -0.5}, shocks={"e": -1})
    T, R = b.build().solve()
    assert R[0, 0] == pytest.approx(1.0)
    b2 = Builder(); b2.var("x"); b2.shock("e")
    b2.eq("x", {"x": 1}, {"x": -1.5}, shocks={"e": -1})
    with pytest.raises(NoSolution):
        b2.build().solve()


# ----------------------------------------------------------------- Kalman filter, smoother

def _ar1_system(rho=0.7, sd=0.5, me=0.2):
    T = np.array([[rho]]); R = np.array([[1.0]]); Q = np.array([[sd ** 2]])
    Z = np.array([[1.0]]); H = np.array([[me ** 2]])
    P0 = np.array([[sd ** 2 / (1 - rho ** 2)]])
    return T, R, Q, Z, H, P0


def test_kalman_loglik_equals_exact_gaussian_with_missing():
    rng = np.random.default_rng(0)
    T, R, Q, Z, H, P0 = _ar1_system()
    n = 12
    y = rng.standard_normal(n)
    y[[3, 7]] = np.nan
    # P0 is the covariance of s(-1); the filter's first prediction is T P0 T' + RQR'
    ll = kfilter(T, R, Q, Z, H, y[:, None], P0).loglik
    rho, v = T[0, 0], P0[0, 0]
    idx = np.flatnonzero(~np.isnan(y))
    cov = np.array([[v * rho ** abs(i - j) for j in range(n)] for i in range(n)]) + np.eye(n) * H[0, 0]
    c = cov[np.ix_(idx, idx)]
    from scipy.stats import multivariate_normal
    exact = multivariate_normal(np.zeros(len(idx)), c).logpdf(y[idx])
    assert ll == pytest.approx(exact, rel=1e-10)


def test_smoother_states_and_shocks_are_consistent():
    rng = np.random.default_rng(1)
    T = np.array([[0.9, 0.1], [0.0, 0.5]]); R = np.eye(2); Q = np.diag([0.3, 0.2])
    Z = np.array([[1.0, 1.0]]); H = np.array([[0.05]])
    P0 = np.eye(2)
    y = rng.standard_normal((20, 1)); y[5] = np.nan
    st, sh = smooth(T, R, Q, Z, H, y, P0)
    for t in range(1, 20):
        assert np.allclose(st[t], T @ st[t - 1] + R @ sh[t], atol=1e-10)


def test_smoother_equals_exact_gaussian_conditional_mean():
    # known answer: stack s(0..n-1) and y; E[s | y] = C_sy C_yy^-1 y (missing y dropped)
    rng = np.random.default_rng(4)
    T = np.array([[0.8, 0.2], [0.0, 0.6]]); R = np.array([[1.0, 0.0], [0.3, 1.0]])
    Q = np.diag([0.4, 0.1]); Z = np.array([[1.0, 0.0], [0.5, 1.0]]); H = np.diag([0.1, 0.2])
    P0 = np.diag([0.7, 0.5])
    n, k = 8, 2
    y = rng.standard_normal((n, 2)); y[2, 1] = np.nan; y[5] = np.nan
    # covariance of states: s(t) = T^{t+1} s(-1) + sum_j T^{t-j} R e(j)
    Tp = [np.linalg.matrix_power(T, i) for i in range(n + 1)]
    Css = np.zeros((n * k, n * k))
    for t in range(n):
        for u in range(n):
            c = Tp[t + 1] @ P0 @ Tp[u + 1].T
            for j in range(min(t, u) + 1):
                c = c + Tp[t - j] @ R @ Q @ R.T @ Tp[u - j].T
            Css[t * k:(t + 1) * k, u * k:(u + 1) * k] = c
    Zb = np.kron(np.eye(n), Z)
    Cyy = Zb @ Css @ Zb.T + np.kron(np.eye(n), H)
    Csy = Css @ Zb.T
    obs = ~np.isnan(y.ravel())
    exact = Csy[:, obs] @ np.linalg.solve(Cyy[np.ix_(obs, obs)], y.ravel()[obs])
    st, _ = smooth(T, R, Q, Z, H, y, P0)
    assert np.allclose(st.ravel(), exact, atol=1e-10)


@pytest.mark.slow
def test_estimation_recovers_trade_parameters_from_simulated_data():
    # recovery: simulate from the model at known parameters, maximise the likelihood over
    # three trade parameters (others at truth), land near the truth
    from scipy import optimize
    true = Mo.unpack(E.prior_mean())
    true.update(eta_x=0.8, phi_x=0.6, kappa_m=0.15)
    ss = Mo.state_space(true, CAL, FV, OBS)
    rng = np.random.default_rng(5)
    n = 1500
    e = rng.standard_normal((n, len(ss.shocks))) * np.sqrt(np.diag(ss.Q))
    states = A.simulate(ss, e)
    Y = states @ ss.Z.T + rng.standard_normal((n, len(OBS))) * np.sqrt(np.diag(ss.H))
    names = ["eta_x", "phi_x", "kappa_m"]

    def nll(z):
        p = dict(true); p.update(dict(zip(names, z)))
        try:
            s2 = Mo.state_space(p, CAL, FV, OBS)
        except Exception:
            return 1e10
        ll = kfilter(s2.T, s2.R, s2.Q, s2.Z, s2.H, Y, s2.P0, burn=4).loglik
        return -ll if np.isfinite(ll) else 1e10
    res = optimize.minimize(nll, [0.5, 0.5, 0.1], method="L-BFGS-B",
                            bounds=[(0.05, 3), (0.01, 0.99), (0.005, 1.0)])
    # tolerance from the estimator itself (docs/testing.md): 3 standard errors from the
    # inverse of the numerical Hessian of the negative log-likelihood at the estimate
    k, h = len(names), 1e-3
    Hn = np.zeros((k, k))
    for i in range(k):
        for j in range(k):
            def at(di, dj):
                z = np.array(res.x, dtype=float); z[i] += di; z[j] += dj
                return nll(z)
            Hn[i, j] = (at(h, h) - at(h, -h) - at(-h, h) + at(-h, -h)) / (4 * h * h)
    se = np.sqrt(np.diag(np.linalg.inv((Hn + Hn.T) / 2)))
    assert np.all(np.isfinite(se)) and np.all(se > 0)
    for est, tru, s_ in zip(res.x, [0.8, 0.6, 0.15], se):
        assert abs(est - tru) < 3 * s_, (est, tru, s_)


# ----------------------------------------------------------------- the model

def test_model_is_determinate_at_prior_mean_and_counts():
    ss = prior_ss()
    assert len(ss.shocks) == len(OBS)            # one shock per observable (plus GDP noise)
    assert np.abs(np.linalg.eigvals(ss.T)).max() <= 1 + 1e-6


def test_gdp_and_price_identities_hold_in_responses():
    ss = prior_ss()
    s = CAL["shares"]
    sy = s["c"] + s["inv"] + s["g"] + s["x"] - s["m"]
    for shock in ss.shocks:
        r = A.irf(ss, shock, 0.01, 12)
        y_id = (s["c"] * r.c + s["inv"] * r.inv + s["g"] * r.g + s["x"] * r.x - s["m"] * r.m) / sy
        assert np.allclose(r.y, y_id, atol=1e-12)
        assert np.allclose(r.tot, r.px - r.pm, atol=1e-12)
        assert np.allclose(r.pc, (1 - CAL["omega_c"]) * r.pN + CAL["omega_c"] * r.pm, atol=1e-12)


def test_euro_prices_are_unchanged_when_dollar_prices_and_euro_rise_together():
    # all foreign USD prices +1% and the euro +1% against the dollar: euro prices unchanged,
    # so nothing domestic moves (exact). The foreign VAR gives prices and the exchange rate
    # the same dynamics here, so expected future euro prices are unchanged too.
    fv = Mo.Foreign(A=np.diag([0.3, 0.2, 0.2, 0.2, 0.2, 0.9]), S=np.diag([1e-4] * 5 + [1e-6]))
    ss = Mo.state_space(Mo.unpack(E.prior_mean()), CAL, fv, OBS)
    H = 20
    paths = {v: np.zeros(H) for v in A.FOREIGN_LEVELS}
    for v in ("pcx_usd", "pmx_usd", "pe_usd", "e"):
        paths[v] = np.full(H, 0.01)
    dev = A.run_scenario(ss, A.Scenario("t", "t", paths, Mo.FOREIGN_SHOCKS), H)
    for v in ("x", "m", "px", "pm", "y", "c", "w", "pN"):
        assert np.allclose(dev[v], 0, atol=1e-12), v


def test_long_run_nominal_homogeneity():
    # a permanent 1% rise in all foreign euro prices: in the long run every domestic price
    # and wage rises 1% and real variables return to baseline
    ss = prior_ss()
    H = 600
    paths = {v: np.zeros(H) for v in A.FOREIGN_LEVELS}
    for v in ("pcx_usd", "pmx_usd", "pe_usd"):
        paths[v] = np.full(H, 0.01)
    dev = A.run_scenario(ss, A.Scenario("t", "t", paths, Mo.FOREIGN_SHOCKS), H).iloc[-1]
    for v in ("px", "pm", "pc", "pN", "pY", "w"):
        assert dev[v] == pytest.approx(0.01, abs=1e-6), v
    for v in ("x", "m", "y", "c", "inv", "tot"):
        assert dev[v] == pytest.approx(0.0, abs=1e-6), v


def test_long_run_export_demand_elasticity():
    # foreign demand 1% higher for good: exports end 1% higher when relative prices settle
    ss = prior_ss()
    H = 600
    paths = {v: np.zeros(H) for v in A.FOREIGN_LEVELS}
    paths["ystar"] = np.full(H, 0.01)
    dev = A.run_scenario(ss, A.Scenario("t", "t", paths, Mo.FOREIGN_SHOCKS), H).iloc[-1]
    p = Mo.unpack(E.prior_mean())
    assert dev["x"] == pytest.approx(0.01 - p["eta_x"] * (dev["px"] - dev["pcx"]), abs=1e-6)


def test_scenario_engine_holds_paths_exactly():
    ss = prior_ss()
    H = 8
    paths = {v: np.zeros(H) for v in A.FOREIGN_LEVELS}
    paths["pe_usd"] = np.r_[np.full(4, 0.2), np.zeros(4)]
    dev = A.run_scenario(ss, A.Scenario("t", "t", paths, Mo.FOREIGN_SHOCKS), H)
    for v, p in paths.items():
        assert np.allclose(dev[v], p, atol=1e-12)


def test_horizon_table_definitions():
    dev = pd.DataFrame({v: np.arange(1, 14) / 100 for v in A.REPORT_VARS})
    t = A.horizon_table(dev)
    assert t.loc["x", "next_quarter"] == pytest.approx(1.0)
    assert t.loc["x", "first_year"] == pytest.approx(2.5)
    assert t.loc["x", "second_year"] == pytest.approx(6.5)
    assert t.loc["x", "end"] == pytest.approx(13.0)
    assert t.loc["x", "cumulative"] == pytest.approx(91.0)


def test_priors_have_the_stated_means_and_sds():
    # integrate the code's own prior density numerically
    from scipy import integrate
    for P in Mo.PARAMS:
        name, kind, m, s_, lo, hi = P
        dens = lambda x: np.exp(E._prior_logpdf(*P, x))     # noqa: E731
        top = min(hi, m + 40 * s_)
        mass = integrate.quad(dens, lo, top, limit=400)[0]
        mean = integrate.quad(lambda x: x * dens(x), lo, top, limit=400)[0] / mass
        assert mass == pytest.approx(1.0, abs=2e-3), name      # bounds cut off almost nothing
        assert mean == pytest.approx(m, rel=2e-2), name
        if kind != "invgamma":   # truncation at the 0.5 bound cuts the inverse gamma tail, so its effective sd is below s (flagged in README section 9)
            var = integrate.quad(lambda x: (x - mean) ** 2 * dens(x), lo, top, limit=400)[0] / mass
            assert np.sqrt(var) == pytest.approx(s_, rel=3e-2), name
    assert np.isfinite(E.log_prior(E.prior_mean()))


def test_transform_round_trip():
    th = E.prior_mean()
    assert np.allclose(E.from_u(E.to_u(th)), th, rtol=1e-12)


# ----------------------------------------------------------------- data: no leakage

def test_dataset_uses_only_information_up_to_the_origin():
    from dsge.data import dataset
    from forecasting.competition import data as CD
    ds = dataset("2019Q4")
    assert ds.levels.index.max() == pd.Period("2019Q4", freq="Q")
    assert ds.calib["io_year"] + CD.IO_PUBLICATION_LAG <= 2019
    # the drifts removed are the means of the window's own data, recomputed here from the
    # window's levels (domestic pandemic quarters excluded), not of a longer sample
    from dsge.data import DIFFED, DOMESTIC, OBS as DOBS, PANDEMIC
    lv = ds.levels
    for v in DOBS:
        d = (lv[v].diff() if v in DIFFED else lv[v]).iloc[1:]
        if v in DOMESTIC:
            d = d.drop([p for p in PANDEMIC if p in d.index])
        assert ds.means[v] == pytest.approx(d.mean(), abs=1e-14), v
    later = dataset("2026Q3")
    assert not np.allclose(ds.means.to_numpy(), later.means.to_numpy(), atol=1e-6)


def _period_end(p) -> pd.Timestamp | None:
    s = str(p).strip()
    for fmt in ("Q", "M", "Y"):
        for cand in (s, s.replace("M", "-"), s.replace("-", "")):
            try:
                return pd.Period(cand, freq=fmt).end_time
            except Exception:
                continue
    if "_" in s:                                    # BIS weight periods such as 2020_2022
        return pd.Period(s.split("_")[1], freq="Y").end_time
    return None


def test_dataset_ignores_garbage_after_the_information_set(monkeypatch):
    # leakage (docs/testing.md): replace every observation published after origin T's
    # cut-off with garbage in every series the DSGE reads; nothing in dataset(T) may move
    import datalayer
    from dsge import data as D
    from forecasting.competition import data as CD
    from forecasting.competition import round3 as R3
    T = pd.Period("2018Q4", freq="Q")
    limit = CD.cutoff(T).end_time               # monthly data up to the cut-off are allowed
    real = datalayer.load

    def poisoned(sid, *a, **k):
        df = real(sid, *a, **k)
        if "period" not in df.columns or "value" not in df.columns:
            return df
        df = df.copy()
        ends = df["period"].map(_period_end)
        late = ends.notna() & (ends > limit)
        if sid.endswith("_A"):                  # annual tables: published three years later,
            # so year T.year - 3 is the latest the origin may use
            late = ends.notna() & (ends > pd.Period(str(T.year - 3), freq="Y").end_time)
        df.loc[late, "value"] = 1e6 + np.arange(late.sum())
        return df

    def build():
        CD.full_data.cache_clear(); R3.extra_data.cache_clear()
        return D.dataset(T)
    clean = build()
    for mod in (datalayer, D.datalayer, CD.datalayer, R3.datalayer):
        monkeypatch.setattr(mod, "load", poisoned)
    dirty = build()
    monkeypatch.undo()
    CD.full_data.cache_clear(); R3.extra_data.cache_clear()
    pd.testing.assert_frame_equal(clean.levels, dirty.levels, check_exact=False, atol=1e-12, rtol=0)
    pd.testing.assert_frame_equal(clean.obs, dirty.obs, check_exact=False, atol=1e-12, rtol=0)
    for key in ("lambda", "sT", "alpha_m", "alpha_N", "sX", "omega_c", "rbar", "beta"):
        assert clean.calib[key] == pytest.approx(dirty.calib[key], abs=1e-12), key
    assert clean.calib["shares"] == pytest.approx(dirty.calib["shares"], abs=1e-12)


def test_io_calibration_accounts_for_all_imports():
    # data identity of the use table for imports: industries + final uses = total use;
    # education (NACE P) is an industry, P3/P5/P6 are final uses
    import datalayer
    from dsge.data import industries, io_calibration
    a = datalayer.load("FI_NAIO_USE_BP_IMP_A")
    a = a[(a.period == "2020") & (a.prd_ava == "CPA_TOTAL")].set_index("ind_use")["value"]
    inds = industries(a.index)
    assert "P" in inds and "P3" not in inds and "P51G" not in inds and "TU" not in inds
    assert a[inds].sum() == pytest.approx(a["TOTAL"], rel=1e-6)
    assert a[inds].sum() + a[["P3", "P5", "P6"]].sum() == pytest.approx(a["TU"], rel=1e-6)
    cal = io_calibration(pd.Period("2023Q4", freq="Q"))
    assert cal["io_year"] == 2020
    assert cal["lambda"] == pytest.approx(a["TOTAL"] / a["TU"], rel=1e-5)   # published total vs sum of rounded cells
    assert sum(cal["w_fin"].values()) == pytest.approx(1.0)
    for k in ("lambda", "sT", "alpha_m", "alpha_N", "sX", "omega_c"):
        assert 0 < cal[k] < 1, k


# ----------------------------------------------------------------- cross-check helpers

def _stub_post(levels: pd.DataFrame, obs: pd.DataFrame | None = None):
    from types import SimpleNamespace
    means = levels.diff().mean()
    ds = SimpleNamespace(levels=levels, means=means, obs=obs if obs is not None else levels)
    return SimpleNamespace(ds=ds, obs_names=list(ds.obs.columns),
                           Y=None if obs is None else obs.to_numpy())


def test_bvar_obs_and_to_levels_round_trip():
    # BVAR log levels -> demeaned log differences -> model deviations -> log levels again
    rng = np.random.default_rng(3)
    idx = pd.period_range("2020Q1", periods=12, freq="Q")
    levels = pd.DataFrame(np.cumsum(rng.normal(0.01, 0.02, (12, 2)), axis=0), index=idx,
                          columns=["x", "px"])
    post = _stub_post(levels)
    fidx = pd.period_range("2023Q1", periods=5, freq="Q")
    lv = pd.DataFrame(levels.iloc[-1].to_numpy() + np.cumsum(rng.normal(0, 0.03, (5, 2)), axis=0),
                      index=fidx, columns=["x", "px"])
    fut = A.bvar_obs(post, lv)
    # first future change is measured from the last observed level, net of the drift
    assert fut["x"].iloc[0] == pytest.approx(lv["x"].iloc[0] - levels["x"].iloc[-1] - post.ds.means["x"])
    dev = pd.DataFrame({"x": np.r_[0.0, np.cumsum(fut["x"])], "px": np.r_[0.0, np.cumsum(fut["px"])]})
    for v in ("x", "px"):
        assert np.allclose(A.to_levels(post, dev, v, 5), lv[v].to_numpy(), atol=1e-12)


def test_fevd_equals_variance_of_simulated_responses():
    ss = prior_ss()
    H = 8
    sd = np.sqrt(np.diag(ss.Q))
    for var in ("x", "pm"):
        share = A.fevd(ss, var, H)
        contrib = pd.Series({s: float((A.irf(ss, s, sd[i], H)[var] ** 2).sum())
                             for i, s in enumerate(ss.shocks)})
        contrib /= contrib.sum()
        assert share.sum() == pytest.approx(1.0, abs=1e-12)
        assert share["foreign (all six)"] == pytest.approx(contrib[Mo.FOREIGN_SHOCKS].sum(), abs=1e-10)
        for s in Mo.DOM_SHOCKS:
            assert share[s] == pytest.approx(contrib[s], abs=1e-10)


def test_condition_reproduces_imposed_future_paths_and_shocks():
    # data simulated from the model: conditioning on the future paths of four observables
    # returns states that reproduce them exactly, and shocks that rebuild the states
    ss = prior_ss()
    rng = np.random.default_rng(11)
    n, H = 60, 6
    e = rng.standard_normal((n + H, len(ss.shocks))) * np.sqrt(np.diag(ss.Q))
    st = A.simulate(ss, e)
    Yall = st @ ss.Z.T
    idx = pd.period_range("2000Q1", periods=n + H, freq="Q")
    obs = pd.DataFrame(Yall[:n], index=idx[:n], columns=OBS)
    post = _stub_post(obs, obs)
    fut = pd.DataFrame(Yall[n:, [OBS.index(c) for c in ("x", "m", "px", "pm")]], index=idx[n:],
                       columns=["x", "m", "px", "pm"])
    sts, shs = A.condition(ss, post, fut)
    Zs = sts.to_numpy() @ ss.Z.T
    for c in fut.columns:
        assert np.allclose(Zs[n:, OBS.index(c)], fut[c].to_numpy(), atol=1e-6)
    rebuilt = A.simulate(ss, shs.to_numpy()[1:], sts.to_numpy()[0])
    assert np.allclose(rebuilt, sts.to_numpy()[1:], atol=1e-6)
    # with the sample masked to the same four series, the other observables are not used
    obs2 = obs.copy(); obs2[["c", "inv", "g"]] = 1e3
    _, sh_a = A.condition(ss, post, fut.iloc[:0], sample_cols=list(fut.columns))
    _, sh_b = A.condition(ss, _stub_post(obs2, obs2), fut.iloc[:0], sample_cols=list(fut.columns))
    assert np.allclose(sh_a.to_numpy(), sh_b.to_numpy(), atol=1e-10)


def test_equilibrium_gaps_known_answers():
    ss = prior_ss()
    p = Mo.unpack(E.prior_mean())
    st = pd.DataFrame(np.zeros((1, len(ss.names))), columns=ss.names)
    g0 = A.equilibrium_gaps(st, p, CAL)
    assert np.allclose(g0.to_numpy(), 0)
    st2 = st.copy(); st2["x"] = 0.01; st2["px"] = 0.02; st2["pcx"] = 0.02
    g = A.equilibrium_gaps(st2, p, CAL)
    assert g["x"].iloc[0] == pytest.approx(0.01)
    assert g["px"].iloc[0] == pytest.approx(0.02)
    # imports react to exports only through final demand: gap moves by -(1-lambda) w_fin_x dx
    assert g["m"].iloc[0] == pytest.approx(-(1 - CAL["lambda"]) * CAL["w_fin"]["x"] * 0.01)


@pytest.mark.slow
def test_rwmh_samples_a_known_distribution():
    # with the log posterior replaced by the prior, the sampler must reproduce prior moments
    from types import SimpleNamespace
    post = SimpleNamespace(logpost=E.log_prior)
    k = len(Mo.NAMES)
    draws, acc = E.rwmh(post, E.prior_mean(), np.eye(k) * 0.5, 60000, 5, scale=2.38 / np.sqrt(k),
                        thin=20)
    draws = draws[500:]
    assert acc > 0                            # the chain moves
    for j in (0, 3, 13):                      # eta_x, phi_x, rho_i
        P = Mo.PARAMS[j]
        x = draws[:, j]
        nb = 25                               # batch means: Monte Carlo standard errors
        b_ = x[: len(x) // nb * nb].reshape(nb, -1)
        mcse_mean = b_.mean(1).std(ddof=1) / np.sqrt(nb)
        mcse_sd = b_.std(1).std(ddof=1) / np.sqrt(nb)
        assert abs(x.mean() - P[2]) < 4 * mcse_mean, (P[0], x.mean(), mcse_mean)
        assert abs(x.std() - P[3]) < 4 * mcse_sd, (P[0], x.std(), mcse_sd)


def test_kalman_burn_in_drops_exactly_the_first_quarters():
    # log p(Y[b:] | Y[:b]) = log p(Y) - log p(Y[:b])
    ss = prior_ss()
    rng = np.random.default_rng(21)
    e = rng.standard_normal((40, len(ss.shocks))) * np.sqrt(np.diag(ss.Q))
    Y = A.simulate(ss, e) @ ss.Z.T + rng.standard_normal((40, len(OBS))) * np.sqrt(np.diag(ss.H))
    full = kfilter(ss.T, ss.R, ss.Q, ss.Z, ss.H, Y, ss.P0, burn=0).loglik
    head = kfilter(ss.T, ss.R, ss.Q, ss.Z, ss.H, Y[:4], ss.P0, burn=0).loglik
    burned = kfilter(ss.T, ss.R, ss.Q, ss.Z, ss.H, Y, ss.P0, burn=4).loglik
    assert burned == pytest.approx(full - head, rel=1e-10, abs=1e-8)


def test_unconditional_forecast_layout_matches_to_levels():
    ss = prior_ss()
    rng = np.random.default_rng(4)
    e = rng.standard_normal((30, len(ss.shocks))) * np.sqrt(np.diag(ss.Q))
    Y = A.simulate(ss, e) @ ss.Z.T
    idx = pd.period_range("2000Q1", periods=30, freq="Q")
    obs = pd.DataFrame(Y, index=idx, columns=OBS)
    post = _stub_post(obs, obs)
    H = 5
    uc = A.unconditional_forecast(ss, post, H)
    st, _ = smooth(ss.T, ss.R, ss.Q, ss.Z, ss.H, Y, ss.P0)
    assert len(uc) == H + 1
    assert np.allclose(uc.iloc[0].to_numpy(), st[-1])
    for h in range(1, H + 1):
        assert np.allclose(uc.iloc[h].to_numpy(), ss.T @ uc.iloc[h - 1].to_numpy())


def test_foreign_var_recovers_known_ar1_block():
    # simulate diagonal AR(1)s with correlated innovations; OLS must recover A and S
    # within a few standard errors (se of an AR(1) coefficient ~ sqrt((1-a^2)/n))
    rng = np.random.default_rng(8)
    a_true = np.array([0.3, 0.5, -0.2, 0.7, 0.1, 0.9])
    L = np.tril(rng.normal(0, 0.3, (6, 6))) + np.eye(6)
    S_true = L @ L.T * 1e-4
    n = 20000
    u = rng.standard_normal((n, 6)) @ np.linalg.cholesky(S_true).T
    y = np.zeros((n, 6))
    for t in range(1, n):
        y[t] = a_true * y[t - 1] + u[t]
    fv = Mo.foreign_var(y)
    assert np.allclose(fv.A, np.diag(np.diag(fv.A)))
    se = np.sqrt((1 - a_true ** 2) / n)
    assert np.all(np.abs(np.diag(fv.A) - a_true) < 4 * se)
    se_s = np.sqrt((S_true ** 2 + np.outer(np.diag(S_true), np.diag(S_true))) / n)
    assert np.all(np.abs(fv.S - S_true) < 4 * se_s)
