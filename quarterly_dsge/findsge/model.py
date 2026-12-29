"""The Finland DSGE: equations, parameters and state-space form.

A small open economy inside the euro area, log-linear, quarterly. It keeps the design of
Tatu's script (ECB rate, euro and world demand exogenous; households that partly live
hand to mouth; prices that react to slack; competitiveness restores equilibrium) and
adds the trade side, wages, labour, investment and foreign debt. The derivation and the
meaning of every symbol are in findsge/README.md; equation names below match it.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from dsge.linear import Builder, NoSolution, System
from findsge.dataset import OBS

FOREIGN_D = ["dystar", "dpcx_f", "dpmx_f", "dpe_f", "ds", "i"]
FOREIGN_SHOCKS = [f"f{k}" for k in range(1, 7)]
DOM_SHOCKS = ["e_c", "e_i", "e_g", "e_a", "e_p", "e_w", "e_x", "e_px", "e_pm", "e_m", "e_d"]
# Timing noise in the level of a quarterly volume: a ship delivered in March, not April,
# moves exports (and inventories) but not production or anyone's decisions.
NOISE = ["x", "m", "inv", "g", "n"]

# Fixed, taken from the Bank of Finland's Aino 2.0 calibration (DP 16/2016, table 2):
# discount factor, depreciation rate, debt elasticity of the foreign-debt premium and
# the wage markup 1.45, i.e. a labour demand elasticity of 1.45/0.45.
FIXED = {"beta": 0.998, "delta": 0.014, "psi": 0.0005, "eps_w": 1.45 / 0.45}

# Estimated: (name, prior, mean, sd, lower, upper, meaning)
PARAMS = [
    ("h", "beta", 0.5, 0.2, 0.0, 0.99, "consumption habit"),
    ("s_r", "beta", 0.3, 0.1, 0.0, 0.9, "share of hand-to-mouth households"),
    ("phi_n", "gamma", 1.0, 0.5, 0.01, 10.0, "inverse labour supply elasticity"),
    ("S", "gamma", 5.0, 2.5, 0.05, 40.0, "investment adjustment cost"),
    ("xi_p", "beta", 0.5, 0.2, 0.01, 0.99, "domestic price stickiness"),
    ("iota_p", "beta", 0.5, 0.2, 0.0, 0.999, "domestic price indexation"),
    ("xi_w", "beta", 0.5, 0.2, 0.01, 0.995, "wage stickiness"),
    ("iota_w", "beta", 0.5, 0.2, 0.0, 0.999, "wage indexation to consumer prices"),
    # trade
    ("eta_x", "gamma", 1.5, 0.2, 0.01, 10.0, "export price elasticity"),
    ("rho_qx", "beta", 0.5, 0.2, 0.0, 0.995, "inertia of foreign buyers' response to export prices"),
    ("xi_x", "beta", 0.5, 0.2, 0.01, 0.99, "export price stickiness"),
    ("phi_x", "beta", 0.5, 0.2, 0.0, 1.0, "share of exports sold at the going world price"),
    ("xi_m", "beta", 0.5, 0.2, 0.01, 0.99, "import price stickiness"),
    ("phi_m", "beta", 0.5, 0.2, 0.0, 1.0, "share of imports bought at the going world price"),
    ("xi_r", "beta", 0.5, 0.2, 0.01, 0.99, "retail stickiness of imported consumer goods"),
    ("theta_e", "beta", 0.15, 0.05, 0.0, 1.0, "energy share of import prices"),
    ("rho_e", "beta", 0.5, 0.2, 0.0, 0.995, "inertia of consumer energy prices"),
    ("sigma_m", "gamma", 0.95, 0.2, 0.0, 10.0, "import substitution elasticity"),
    ("rho_qm", "beta", 0.5, 0.2, 0.0, 0.995, "inertia of Finnish buyers' response to import prices"),
    # shock persistence
    ("rho_c", "beta", 0.5, 0.2, 0.0, 0.99, "persistence, consumption preference"),
    ("rho_i", "beta", 0.5, 0.2, 0.0, 0.99, "persistence, investment"),
    ("rho_g", "beta", 0.8, 0.1, 0.0, 0.995, "persistence, government consumption"),
    ("rho_a", "beta", 0.3, 0.15, 0.0, 0.99, "persistence, productivity growth"),
    ("rho_zx", "beta", 0.8, 0.1, 0.0, 0.995, "persistence, export market share"),
    ("rho_zm", "beta", 0.8, 0.1, 0.0, 0.995, "persistence, import preference"),
    ("rho_d", "beta", 0.5, 0.2, 0.0, 0.995, "persistence, inventories and discrepancy in GDP"),
] + [(f"sd_{s}", "invgamma", 0.01, 0.02, 1e-5, 0.5, f"standard deviation of {s}") for s in DOM_SHOCKS
] + [(f"sd_v_{v}", "invgamma", 0.01, 0.02, 1e-5, 0.5, f"timing noise in the level of {v}") for v in NOISE]
NAMES = [p[0] for p in PARAMS]


@dataclass
class Foreign:
    A: np.ndarray        # VAR(1) coefficients on FOREIGN_D
    S: np.ndarray        # innovation covariance


def foreign_var(obs_foreign: np.ndarray) -> Foreign:
    """Foreign block on the demeaned foreign observables (rows = quarters, columns =
    FOREIGN_D): each variable an AR(1) estimated by OLS (diagonal A), innovations with a
    full covariance matrix, so foreign shocks are correlated within the quarter. Finland is
    too small to affect the block (block exogeneity). A diagonal A keeps agents'
    expectations of one foreign variable from depending on the others' lags, which would
    otherwise leak reduced-form lag correlations into the scenarios."""
    Y, X = obs_foreign[1:], obs_foreign[:-1]
    a = np.array([X[:, k] @ Y[:, k] / (X[:, k] @ X[:, k]) for k in range(Y.shape[1])])
    U = Y - X * a
    S = U.T @ U / (len(Y) - 1)
    return Foreign(A=np.diag(a), S=S)


def calvo(xi: float, beta: float) -> float:
    """Slope of a Calvo price curve when a share xi of prices is not reset."""
    return (1 - xi) * (1 - beta * xi) / xi


def build(p: dict, cal: dict, fv: Foreign) -> System:
    f_ = FIXED | cal.get("fixed", {})
    be, de, psi = f_["beta"], f_["delta"], f_["psi"]
    # real rigidity: below 1, a firm raises its price by less when costs rise, because it
    # loses more customers the further it is above its rivals. 1 in the model; varied in
    # sensitivity.py only
    rigid = f_.get("rigidity", 1.0)
    S, mu, al = cal["shares"], cal["mu"], cal["alpha"]
    uses = ("c", "inv", "g", "x")
    sm = sum(S[k] * mu[k] for k in uses)               # = import share of GDP
    b = Builder()
    b.var(*FOREIGN_D, "ystar", "pcx_f", "pmx_f", "pe_f", "s", "pcx", "pmx", "pe")
    b.var("rr", "co", "cr", "c", "zc", "tq", "rkr", "inv", "zi", "k", "g", "da", "a", "n", "yh", "mc",
          "ph", "dph", "w", "dw", "pc", "dpc", "pinv", "pg", "mcx",
          "x", "zx", "pxs", "dpxs", "px", "pms", "dpms", "pm", "m", "zm", "pmr", "dpmr", "pen", "qg", "rg",
          "y", "py", "nx", "bf", "tot", "q",
          "dx", "dm", "dpx", "dpm", "dc", "zd", "o_y", *[f"v_{v}" for v in NOISE],
          *[f"o_{v}" for v in NOISE])
    b.shock(*FOREIGN_SHOCKS, *DOM_SHOCKS, *[f"v_{v}" for v in NOISE])

    # ---- abroad: exogenous AR(1)s in growth rates (the ECB rate in level), Cholesky shocks
    C = np.linalg.cholesky(fv.S)
    for k, v in enumerate(FOREIGN_D):
        b.eq(f"foreign_{v}", {v: 1.0}, {v: -fv.A[k, k]},
             shocks={f: -C[k, j] for j, f in enumerate(FOREIGN_SHOCKS)})
    for lvl in ("ystar", "pcx_f", "pmx_f", "pe_f", "s"):
        b.eq(f"level_{lvl}", {lvl: 1.0, f"d{lvl}": -1.0}, {lvl: -1.0})
    for eur in ("pcx", "pmx", "pe"):                   # euro price = partner-currency price + s
        b.eq(f"euro_{eur}", {eur: 1.0, f"{eur}_f": -1.0, "s": -1.0})

    # ---- households
    h = p["h"]
    b.eq("real_rate", {"rr": 1.0, "i": -1.0, "bf": psi}, lead={"dpc": 1.0})
    b.eq("euler", {"co": 1.0, "rr": (1 - h) / (1 + h), "zc": -1.0}, {"co": -h / (1 + h)},
         lead={"co": -1 / (1 + h)})
    b.eq("hand_to_mouth", {"cr": 1.0, "w": -1.0, "n": -1.0, "pc": 1.0})
    b.eq("consumption", {"c": 1.0, "co": -(1 - p["s_r"]), "cr": -p["s_r"]})
    b.eq("shock_c", {"zc": 1.0}, {"zc": -p["rho_c"]}, shocks={"e_c": -1.0})
    # wages: Calvo with indexation to last quarter's consumer prices
    kw = rigid * calvo(p["xi_w"], be) / (1 + p["phi_n"] * f_["eps_w"])
    b.eq("wage_curve", {"dw": 1.0, "dpc": be * p["iota_w"], "pc": -kw, "n": -kw * p["phi_n"],
                        "c": -kw / (1 - h), "w": kw},
         {"dpc": -p["iota_w"], "c": kw * h / (1 - h)}, lead={"dw": -be}, shocks={"e_w": -1.0})
    b.eq("dw", {"dw": 1.0, "w": -1.0}, {"w": 1.0})
    # investment and capital
    b.eq("investment", {"inv": 1.0, "tq": -1 / ((1 + be) * p["S"]), "pinv": 1 / ((1 + be) * p["S"]),
                        "pc": -1 / ((1 + be) * p["S"]), "zi": -1.0},
         {"inv": -1 / (1 + be)}, lead={"inv": -be / (1 + be)})
    b.eq("shock_i", {"zi": 1.0}, {"zi": -p["rho_i"]}, shocks={"e_i": -1.0})
    b.eq("capital_value", {"tq": 1.0, "rr": 1.0},
         lead={"rkr": -(1 - be * (1 - de)), "tq": -be * (1 - de)})
    b.eq("capital", {"k": 1.0, "inv": -de}, {"k": -(1 - de)})
    b.eq("government", {"g": 1.0, "a": -(1 - p["rho_g"])}, {"g": -p["rho_g"]}, shocks={"e_g": -1.0})

    # ---- domestic firms: Cobb-Douglas in capital and labour, Calvo prices
    b.eq("productivity_growth", {"da": 1.0}, {"da": -p["rho_a"]}, shocks={"e_a": -1.0})
    b.eq("productivity", {"a": 1.0, "da": -1.0}, {"a": -1.0})
    b.eq("production", {"yh": 1.0, "n": -(1 - al), "a": -(1 - al)}, {"k": -al})
    b.eq("factor_demand", {"rkr": 1.0, "pc": 1.0, "w": -1.0, "n": -1.0}, {"k": 1.0})
    b.eq("marginal_cost", {"mc": 1.0, "rkr": -al, "pc": -al, "w": -(1 - al), "a": 1 - al})
    ip = p["iota_p"]
    b.eq("price_curve", {"dph": 1.0 + be * ip, "mc": -rigid * calvo(p["xi_p"], be),
                         "ph": rigid * calvo(p["xi_p"], be)},
         {"dph": -ip}, lead={"dph": -be}, shocks={"e_p": -1.0})
    b.eq("dph", {"dph": 1.0, "ph": -1.0}, {"ph": 1.0})

    # ---- final goods: domestic value added + imports (CES), prices by use
    # consumers buy fuel directly: its price pen follows the world energy price with a lag;
    # other imported consumer goods reach the shop at a sticky retail price pmr
    we, fm = cal["w_e"], p["phi_m"]
    b.eq("consumer_energy_price", {"pen": 1.0, "pe": -(1 - p["rho_e"])}, {"pen": -p["rho_e"]})
    kr = calvo(p["xi_r"], be)
    b.eq("retail_import_price", {"dpmr": 1.0, "pmx": -kr * fm, "pms": -kr * (1 - fm), "pmr": kr},
         lead={"dpmr": -be})
    b.eq("dpmr", {"dpmr": 1.0, "pmr": -1.0}, {"pmr": 1.0})
    b.eq("price_c", {"pc": 1.0, "ph": -(1 - mu["c"]), "pmr": -(mu["c"] - we), "pen": -we})
    for use, pr in (("inv", "pinv"), ("g", "pg"), ("x", "mcx")):
        b.eq(f"price_{use}", {pr: 1.0, "ph": -(1 - mu[use]), "pm": -mu[use]})
    b.eq("dpc", {"dpc": 1.0, "pc": -1.0}, {"pc": 1.0})
    # buyers react to relative prices with a lag: rg follows p_m - p_H, qg follows
    # competitiveness; the long-run elasticities are sigma_m and eta_x
    sig, rm, rx = p["sigma_m"], p["rho_qm"], p["rho_qx"]
    b.eq("import_price_signal", {"rg": 1.0, "pm": -(1 - rm), "ph": 1 - rm}, {"rg": -rm})
    b.eq("export_price_signal", {"qg": 1.0, "q": -(1 - rx)}, {"qg": -rx})
    im, dm = {"m": 1.0, "rg": 0.0, "zm": 0.0}, {"yh": 1.0, "rg": 0.0, "zm": 0.0}
    for k in uses:
        wm, wh = S[k] * mu[k] / sm, S[k] * (1 - mu[k]) / (1.0)
        im[k] = -wm
        im["rg"] += wm * sig * (1 - mu[k])
        im["zm"] -= wm * (1 - mu[k])
        dm[k] = -wh
        dm["rg"] -= wh * sig * mu[k]
        dm["zm"] += wh * mu[k]
    b.eq("imports", im)
    b.eq("domestic_output", dm)
    b.eq("shock_m", {"zm": 1.0}, {"zm": -p["rho_zm"]}, shocks={"e_m": -1.0})

    # ---- exports and trade prices
    b.eq("exports", {"x": 1.0, "ystar": -1.0, "qg": -p["eta_x"], "zx": -1.0})
    b.eq("shock_x", {"zx": 1.0}, {"zx": -p["rho_zx"]}, shocks={"e_x": -1.0})
    kx, km = calvo(p["xi_x"], be), calvo(p["xi_m"], be)
    b.eq("export_price_sticky", {"dpxs": 1.0, "mcx": -kx, "pxs": kx}, lead={"dpxs": -be},
         shocks={"e_px": -1.0})
    b.eq("dpxs", {"dpxs": 1.0, "pxs": -1.0}, {"pxs": 1.0})
    b.eq("export_price", {"px": 1.0, "pcx": -p["phi_x"], "pxs": -(1 - p["phi_x"])})
    b.eq("import_price_sticky", {"dpms": 1.0, "pmx": -km, "pms": km}, lead={"dpms": -be},
         shocks={"e_pm": -1.0})
    b.eq("dpms", {"dpms": 1.0, "pms": -1.0}, {"pms": 1.0})
    te = p["theta_e"]
    b.eq("import_price", {"pm": 1.0, "pe": -te, "pmx": -(1 - te) * fm, "pms": -(1 - te) * (1 - fm)})

    # ---- accounting
    b.eq("gdp", {"y": 1.0, **{k: -S[k] for k in uses}, "m": sm})
    b.eq("gdp_deflator", {"py": 1.0, "pc": -S["c"], "pinv": -S["inv"], "pg": -S["g"], "px": -S["x"],
                          "pm": sm})
    b.eq("net_exports", {"nx": 1.0, "x": -S["x"], "px": -S["x"], "m": sm, "pm": sm,
                         "y": S["x"] - sm, "py": S["x"] - sm})
    b.eq("foreign_assets", {"bf": 1.0, "nx": -1.0}, {"bf": -1 / be})
    b.eq("terms_of_trade", {"tot": 1.0, "px": -1.0, "pm": 1.0})
    b.eq("competitiveness", {"q": 1.0, "pcx": -1.0, "px": 1.0})
    for d, v in (("dx", "x"), ("dm", "m"), ("dpx", "px"), ("dpm", "pm"), ("dc", "c")):
        b.eq(d, {d: 1.0, v: -1.0}, {v: 1.0})
    # ---- what the statistics show (growth rates): the model variable plus timing noise;
    # published GDP also contains inventories and the statistical discrepancy zd
    for v in NOISE:
        b.eq(f"noise_{v}", {f"v_{v}": 1.0}, shocks={f"v_{v}": -1.0})
        b.eq(f"observed_{v}", {f"o_{v}": 1.0, v: -1.0, f"v_{v}": -1.0}, {v: 1.0, f"v_{v}": 1.0})
    b.eq("shock_d", {"zd": 1.0}, {"zd": -p["rho_d"]}, shocks={"e_d": -1.0})
    b.eq("observed_y", {"o_y": 1.0, "y": -1.0, "zd": -1.0}, {"y": 1.0, "zd": 1.0})
    return b.build()


OBS_MAP = {"ystar": "dystar", "pcx_f": "dpcx_f", "pmx_f": "dpmx_f", "pe_f": "dpe_f", "s": "ds",
           "i": "i", "x": "o_x", "m": "o_m", "px": "dpx", "pm": "dpm", "c": "dc", "inv": "o_inv",
           "g": "o_g", "y": "o_y", "pc": "dpc", "w": "dw", "n": "o_n"}


@dataclass
class StateSpace:
    names: list
    shocks: list
    T: np.ndarray
    R: np.ndarray
    Q: np.ndarray
    Z: np.ndarray
    H: np.ndarray             # zero: all noise is modelled as shocks
    P0: np.ndarray

    def lagged(self):
        """(A, B, D, G, P0) of the same system written on the variables with a nonzero lag
        coefficient only: k(t) = A k(t-1) + B e(t), y(t) = D k(t-1) + G e(t). Exact, because
        no other variable feeds the future; about half the size, so the likelihood is fast."""
        k = np.flatnonzero(np.abs(self.T).max(axis=0) > 1e-13)
        return (self.T[np.ix_(k, k)], self.R[k], (self.Z @ self.T)[:, k], self.Z @ self.R,
                self.P0[np.ix_(k, k)])


def state_space(p: dict, cal: dict, fv: Foreign, obs_names=OBS) -> StateSpace:
    sys_ = build(p, cal, fv)
    T, R = sys_.solve()
    names = sys_.names
    Q = np.diag([1.0] * len(FOREIGN_SHOCKS) + [p[f"sd_{s}"] ** 2 for s in sys_.shocks[len(FOREIGN_SHOCKS):]])
    Z = np.zeros((len(obs_names), len(names)))
    for k, o in enumerate(obs_names):
        Z[k, names.index(OBS_MAP[o])] = 1.0
    # initial covariance: 128 years of shocks from the steady state (doubling algorithm),
    # so the unit-root directions are wide but the long-run relations hold
    P, A = R @ Q @ R.T, T.copy()
    for _ in range(9):
        P = P + A @ P @ A.T
        A = A @ A
    return StateSpace(names, sys_.shocks, T, R, Q, Z, np.zeros((len(obs_names),) * 2), (P + P.T) / 2)


def unpack(theta) -> dict:
    return dict(zip(NAMES, map(float, theta)))


__all__ = ["PARAMS", "NAMES", "build", "state_space", "foreign_var", "NoSolution"]
