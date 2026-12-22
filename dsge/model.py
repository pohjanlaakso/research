"""The trade DSGE: equations, parameters and the state-space form.

Notation (all in log deviations from the in-window deterministic drift of each observed
series; i is the euro-area three-month rate in quarterly decimals, demeaned). The math is
written out in dsge/README.md, section "Equations"; the equation names below match it.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from dsge.linear import Builder, NoSolution, System

FOREIGN_D = ["dystar", "dpcx_usd", "dpmx_usd", "dpe_usd", "de", "i"]   # foreign VAR(1) vector
FOREIGN_SHOCKS = [f"f{k}" for k in range(1, 7)]                        # Cholesky innovations
DOM_SHOCKS = ["e_x", "e_px", "e_pm", "e_m", "e_c", "e_inv", "e_g", "e_pN", "e_w", "e_a"]

# Estimated parameters: (name, prior, prior mean, prior sd, lower, upper).
# Priors are weakly informative choices of this project (not taken from a paper);
# bounds are economic sign restrictions. Flagged for Tatu's review in the report.
PARAMS = [
    # trade block
    ("eta_x", "gamma", 1.0, 0.5, 0.01, 10.0),     # export price elasticity
    ("rho_x", "beta", 0.7, 0.15, 0.0, 0.99),      # export partial adjustment
    ("omega", "beta", 0.5, 0.2, 0.0, 1.0),        # weight of own cost in the export price target
    ("phi_x", "beta", 0.5, 0.2, 0.0, 1.0),        # short-run pass-through, export prices
    ("phi_m", "beta", 0.5, 0.2, 0.0, 1.0),        # short-run pass-through, import prices
    ("kappa_x", "gamma", 0.1, 0.05, 1e-4, 2.0),   # export price adjustment speed
    ("kappa_m", "gamma", 0.1, 0.05, 1e-4, 2.0),   # import price adjustment speed
    ("theta_e", "beta", 0.2, 0.1, 0.0, 1.0),      # energy weight in import costs
    ("sigma_m", "gamma", 0.5, 0.3, 0.0, 5.0),     # import substitution elasticity
    ("rho_zx", "beta", 0.8, 0.1, 0.0, 0.995),     # market-share shock persistence
    ("rho_zm", "beta", 0.8, 0.1, 0.0, 0.995),     # import-preference shock persistence
    # domestic block (semi-structural)
    ("rho_c", "beta", 0.7, 0.15, 0.0, 0.99),
    ("sigma_c", "gamma", 0.5, 0.3, 0.0, 10.0),    # real-rate effect on consumption
    ("rho_i", "beta", 0.7, 0.15, 0.0, 0.99),
    ("sigma_i", "gamma", 1.0, 0.5, 0.0, 20.0),    # real-rate effect on investment
    ("rho_g", "beta", 0.8, 0.1, 0.0, 0.995),
    ("kappa_N", "gamma", 0.1, 0.05, 1e-4, 2.0),   # non-tradable price adjustment speed
    ("zeta_w", "beta", 0.5, 0.2, 0.0, 0.99),      # wage-growth persistence
    ("mu_w", "gamma", 0.05, 0.03, 0.0, 1.0),      # wage error correction to productivity
] + [(f"sd_{s}", "invgamma", 0.01, 0.02, 1e-5, 0.5) for s in DOM_SHOCKS] + [
    ("sd_me_y", "invgamma", 0.005, 0.01, 1e-5, 0.5),  # GDP: statistical discrepancy
]
NAMES = [p[0] for p in PARAMS]
TRADE_PARAMS = NAMES[:11]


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


def build(p: dict, cal: dict, fv: Foreign) -> System:
    s = cal["shares"]
    sc, si, sg, sx, sm = s["c"], s["inv"], s["g"], s["x"], s["m"]
    sd = sc + si + sg
    beta = cal["beta"]
    am, aN, sX, sT, lam, wc = (cal["alpha_m"], cal["alpha_N"], cal["sX"], cal["sT"],
                               cal["lambda"], cal["omega_c"])
    wf = cal["w_fin"]
    b = Builder()
    b.var(*FOREIGN_D, "ystar", "pcx_usd", "pmx_usd", "pe_usd", "e", "pcx", "pmx", "pe")
    b.var("x", "zx", "px", "dpx", "pxs", "dpxs", "mcT", "pm", "dpm", "pms", "dpms", "yT", "d", "mint", "mfin", "zm", "m",
          "c", "r", "inv", "g", "y", "pN", "dpN", "pc", "dpc", "pY", "w", "dw", "aT",
          "dx", "dm", "dc", "dinv", "dg", "dy", "tot", "comp", "nx")
    b.shock(*FOREIGN_SHOCKS, *DOM_SHOCKS)
    # --- foreign block: VAR(1) in differences (and the rate level), Cholesky innovations
    C = np.linalg.cholesky(fv.S)
    for k, v in enumerate(FOREIGN_D):
        b.eq(f"var_{v}", {v: 1.0}, {u: -fv.A[k, j] for j, u in enumerate(FOREIGN_D)},
             shocks={f: -C[k, j] for j, f in enumerate(FOREIGN_SHOCKS)})
    for lvl, dv in (("ystar", "dystar"), ("pcx_usd", "dpcx_usd"), ("pmx_usd", "dpmx_usd"),
                    ("pe_usd", "dpe_usd"), ("e", "de")):
        b.eq(f"lvl_{lvl}", {lvl: 1.0, dv: -1.0}, {lvl: -1.0})
    for eur, usd in (("pcx", "pcx_usd"), ("pmx", "pmx_usd"), ("pe", "pe_usd")):
        b.eq(f"eur_{eur}", {eur: 1.0, usd: -1.0, "e": 1.0})     # euro price = USD price - log(USD per EUR)
    # --- trade block
    rx = p["rho_x"]
    b.eq("exports", {"x": 1.0, "ystar": -(1 - rx), "px": (1 - rx) * p["eta_x"],
                     "pcx": -(1 - rx) * p["eta_x"], "zx": -1.0}, {"x": -rx})
    b.eq("market_share", {"zx": 1.0}, {"zx": -p["rho_zx"]}, shocks={"e_x": -1.0})
    b.eq("dpx", {"dpx": 1.0, "px": -1.0}, {"px": 1.0})
    # export price target: weight omega on own marginal cost (producer-currency pricing),
    # 1 - omega on competitors' euro prices (pricing to market / local-currency pricing)
    b.eq("export_target", {"pxs": 1.0, "mcT": -p["omega"], "pcx": -(1 - p["omega"])})
    b.eq("dpxs", {"dpxs": 1.0, "pxs": -1.0}, {"pxs": 1.0})
    # hybrid price curve: short-run pass-through phi_x of target changes, forward-looking
    # Calvo term, error correction kappa_x to the target (long-run homogeneity)
    b.eq("export_price", {"dpx": 1.0, "dpxs": -p["phi_x"], "pxs": -p["kappa_x"], "px": p["kappa_x"]},
         lead={"dpx": -(1 - p["phi_x"]) * beta}, shocks={"e_px": -1.0})
    b.eq("tradable_cost", {"mcT": 1.0, "pm": -am, "w": -(1 - am), "aT": (1 - am)})
    b.eq("dpm", {"dpm": 1.0, "pm": -1.0}, {"pm": 1.0})
    b.eq("import_target", {"pms": 1.0, "pmx": -(1 - p["theta_e"]), "pe": -p["theta_e"]})
    b.eq("dpms", {"dpms": 1.0, "pms": -1.0}, {"pms": 1.0})
    b.eq("import_price", {"dpm": 1.0, "dpms": -p["phi_m"], "pms": -p["kappa_m"], "pm": p["kappa_m"]},
         lead={"dpm": -(1 - p["phi_m"]) * beta}, shocks={"e_pm": -1.0})
    b.eq("tradable_output", {"yT": 1.0, "x": -sX, "d": -(1 - sX)})
    b.eq("domestic_demand", {"d": 1.0, "c": -sc / sd, "inv": -si / sd, "g": -sg / sd})
    b.eq("intermediate_imports", {"mint": 1.0, "yT": -sT, "d": -(1 - sT),
                                  "pm": p["sigma_m"], "pY": -p["sigma_m"]})
    b.eq("final_imports", {"mfin": 1.0, "c": -wf["c"], "g": -wf["g"], "inv": -wf["inv"],
                           "x": -wf["x"], "pm": p["sigma_m"], "pc": -p["sigma_m"], "zm": -1.0})
    b.eq("import_preference", {"zm": 1.0}, {"zm": -p["rho_zm"]}, shocks={"e_m": -1.0})
    b.eq("imports", {"m": 1.0, "mint": -lam, "mfin": -(1 - lam)})
    # --- domestic block
    b.eq("real_rate", {"r": 1.0, "i": -1.0}, lead={"dpc": 1.0})
    b.eq("consumption", {"c": 1.0, "y": -(1 - p["rho_c"]), "r": p["sigma_c"]},
         {"c": -p["rho_c"]}, shocks={"e_c": -1.0})
    b.eq("investment", {"inv": 1.0, "y": -(1 - p["rho_i"]), "r": p["sigma_i"]},
         {"inv": -p["rho_i"]}, shocks={"e_inv": -1.0})
    b.eq("government", {"g": 1.0, "aT": -(1 - p["rho_g"])}, {"g": -p["rho_g"]},
         shocks={"e_g": -1.0})
    sy = sc + si + sg + sx - sm       # shares normalised to sum to one (inventories excluded)
    b.eq("gdp_identity", {"y": 1.0, "c": -sc / sy, "inv": -si / sy, "g": -sg / sy, "x": -sx / sy,
                          "m": sm / sy})
    b.eq("dpN", {"dpN": 1.0, "pN": -1.0}, {"pN": 1.0})
    b.eq("nontradable_price", {"dpN": 1.0, "w": -p["kappa_N"] * (1 - aN), "aT": p["kappa_N"] * (1 - aN),
                               "pm": -p["kappa_N"] * aN, "pN": p["kappa_N"]},
         lead={"dpN": -beta}, shocks={"e_pN": -1.0})
    b.eq("consumption_deflator", {"pc": 1.0, "pN": -(1 - wc), "pm": -wc})
    b.eq("dpc", {"dpc": 1.0, "pc": -1.0}, {"pc": 1.0})
    b.eq("gdp_deflator", {"pY": 1.0, "pc": -(sc + si) / sy, "pN": -sg / sy, "px": -sx / sy,
                          "pm": sm / sy})
    b.eq("wages", {"dw": 1.0, "dpc": -(1 - p["zeta_w"])},
         {"dw": -p["zeta_w"], "w": p["mu_w"], "pY": -p["mu_w"], "aT": -p["mu_w"]},
         shocks={"e_w": -1.0})
    b.eq("dw", {"dw": 1.0, "w": -1.0}, {"w": 1.0})
    b.eq("productivity", {"aT": 1.0}, {"aT": -1.0}, shocks={"e_a": -1.0})
    for v in ("x", "m", "c", "inv", "g", "y"):
        b.eq(f"d{v}", {f"d{v}": 1.0, v: -1.0}, {v: 1.0})
    b.eq("terms_of_trade", {"tot": 1.0, "px": -1.0, "pm": 1.0})
    b.eq("competitiveness", {"comp": 1.0, "px": -1.0, "pcx": 1.0})
    b.eq("net_exports", {"nx": 1.0, "x": -sx, "px": -sx, "m": sm, "pm": sm,
                         "y": (sx - sm), "pY": (sx - sm)})
    return b.build()


# observables -> model variables (obs are log differences except i)
OBS_MAP = {"ystar": "dystar", "pcx_usd": "dpcx_usd", "pmx_usd": "dpmx_usd", "pe_usd": "dpe_usd",
           "e": "de", "i": "i", "x": "dx", "m": "dm", "px": "dpx", "pm": "dpm", "c": "dc",
           "inv": "dinv", "g": "dg", "y": "dy", "pc": "dpc", "w": "dw"}
UNIT_ROOT_STATES = ("ystar", "pcx_usd", "pmx_usd", "pe_usd", "e", "aT")


@dataclass
class StateSpace:
    names: list
    shocks: list
    T: np.ndarray
    R: np.ndarray
    Q: np.ndarray
    Z: np.ndarray
    H: np.ndarray
    P0: np.ndarray


def state_space(p: dict, cal: dict, fv: Foreign, obs_names: list[str]) -> StateSpace:
    sys_ = build(p, cal, fv)
    Tm, Rm = sys_.solve()
    names = sys_.names
    ix = {v: i for i, v in enumerate(names)}
    Q = np.diag([1.0] * len(FOREIGN_SHOCKS) + [p[f"sd_{s}"] ** 2 for s in DOM_SHOCKS])
    Z = np.zeros((len(obs_names), len(names)))
    for k, o in enumerate(obs_names):
        Z[k, ix[OBS_MAP[o]]] = 1.0
    H = np.zeros((len(obs_names),) * 2)
    H[obs_names.index("y"), obs_names.index("y")] = p["sd_me_y"] ** 2
    # initial covariance: stationary part from a long simulation of P, unit roots diffuse
    RQR = Rm @ Q @ Rm.T
    P = RQR.copy()
    for _ in range(200):
        P = Tm @ P @ Tm.T + RQR
    P0 = P + np.diag([1.0 if v in UNIT_ROOT_STATES else 0.0 for v in names])
    return StateSpace(names, sys_.shocks, Tm, Rm, Q, Z, H, P0)


def unpack(theta: np.ndarray) -> dict:
    return dict(zip(NAMES, map(float, theta)))


__all__ = ["PARAMS", "NAMES", "build", "state_space", "foreign_var", "NoSolution"]
