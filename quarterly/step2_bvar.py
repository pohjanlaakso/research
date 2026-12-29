"""Step 2 of 3: forecast export and import volumes and prices with the Bayesian VAR.

    python step2_bvar.py                  # the newest origin step 1 prepared
    python step2_bvar.py --origin 2026Q3  # the newest run of that origin (--run names one)

The model is B1-CPB-L2, the baseline of the model competition: a Bayesian VAR in log
levels of ten variables (settings.toml [bvar]) with two lags. In outline:

  1. Read the ten variables that step 1 prepared.
  2. Choose how tightly to shrink the VAR towards random walks (the prior), by
     maximising the marginal likelihood: the "hyperparameters" lambda, mu and delta,
     plus four parameters that let the shock variance jump in 2020-2021 (pandemic).
  3. Draw 2000 sets of coefficients and shock variances from the posterior and simulate
     a path to Q4 of year + 3 with each: the spread of the paths is the forecast uncertainty.
     Indicator quarters not yet published at the origin are drawn anew for each path.
  4. Report the median path and the 10th and 90th percentiles of the four targets.

The prior (Banbura, Giannone and Reichlin 2010; Giannone, Lenza and Primiceri 2015) is
written as artificial "dummy" observations added to the data, which makes the posterior
a standard Normal-inverse-Wishart one. The pandemic scaling follows Lenza and Primiceri
(2022).

Output: runs/<origin>/<run>/forecasts/BVAR.csv, BVAR_annual.csv, BVAR.png.
"""
from __future__ import annotations

import argparse
import math

import common as C  # sets the numerical environment before numpy is imported

import numpy as np
import pandas as pd
from scipy import optimize
from scipy.linalg import solve_triangular
from scipy.special import multigammaln
from scipy.stats import invwishart

S = C.SETTINGS["bvar"]
PANDEMIC = C.quarter(S["pandemic_first_quarter"])
TARGETS = ["x_vol", "m_vol", "x_p", "m_p"]

COVERAGE_NOTE = """How far to trust the 10th-90th percentile bands: in the backtest (origins 2013Q1-2026Q2)
these nominal 80% bands held 90-100% of the outcomes for volumes (too wide) and 64-74% for
prices (too narrow). Read the price bands as a lower bound on the uncertainty."""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--origin", help="origin quarter, e.g. 2026Q3 (default: the newest prepared)")
    ap.add_argument("--run", help="run folder of that origin, e.g. 20261228_101500 (default: the newest)")
    a = ap.parse_args()

    folder = C.pick_run(a.origin, a.run)
    data = C.read_table(folder / "data" / "bvar_quarterly.csv", "Q")
    history = C.read_table(folder / "data" / "history.csv", "Q")
    origin = data.index[-1]
    print(f"BVAR (B1-CPB-L2), origin {origin}, sample {data.index[0]}-{origin}, "
          f"{data.shape[1]} variables, {S['lags']} lags")

    hyper = fit_hyperparameters(data)
    print(f"prior tightness lambda = {hyper.lam:.3f}, sum-of-coefficients mu = {hyper.mu:.4f}, "
          f"single-unit-root delta = {hyper.delta:.3f}; optimiser converged: {hyper.converged}")
    unpublished = C.read_json(folder / "data" / "info.json")["bvar"]["edge_filled_quarters"]
    if not S["draw_unpublished_quarters"]:
        unpublished = {}
    paths = simulate_paths(data, hyper, unpublished)      # draws x quarters x variables

    bands = {}
    for col in TARGETS:
        p = paths[:, :, list(data.columns).index(col)]
        bands[col] = {"median": np.median(p, 0), "p10": np.quantile(p, 0.1, 0), "p90": np.quantile(p, 0.9, 0)}
    table = C.forecast_table("BVAR", origin, history, bands)
    annual = C.annual_growth(table, history, origin)
    C.save_forecast(folder, "BVAR", table, annual, history, origin)
    print("\n" + COVERAGE_NOTE)
    C.write_json({"lambda": hyper.lam, "mu": hyper.mu, "delta": hyper.delta,
                  "pandemic_scale": list(hyper.pandemic), "optimiser_converged": hyper.converged},
                 folder / "forecasts" / "BVAR_hyperparameters.json")


# ============================================================================ the data matrices
def lagged(Z: np.ndarray, p: int) -> tuple[np.ndarray, np.ndarray]:
    """Y (each quarter) and X (its p lags, then a constant) of a VAR(p)."""
    T = Z.shape[0]
    X = np.hstack([Z[p - l - 1:T - l - 1] for l in range(p)] + [np.ones((T - p, 1))])
    return Z[p:], X


def pandemic_scale(quarters, pandemic: tuple) -> np.ndarray:
    """How much larger the shocks are in each quarter: s0, s1, s2 in 2020Q1-Q3, then
    decaying back to 1 at rate rho; 1 before the pandemic."""
    s0, s1, s2, rho = pandemic
    out = np.ones(len(quarters))
    for i, t in enumerate(quarters):
        j = (t - PANDEMIC).n
        if j == 0: out[i] = s0
        elif j == 1: out[i] = s1
        elif j == 2: out[i] = s2
        elif j > 2: out[i] = 1 + (s2 - 1) * rho ** (j - 2)
    return out


# ============================================================================ the prior
def prior_dummies(Z: np.ndarray, sigma: np.ndarray, p: int, lam: float, mu: float, delta: float):
    """The prior as dummy observations (Yd, Xd), stacked in this order:

    Minnesota    each variable is a random walk; lag l is shrunk to zero with
                 tightness lam / l (smaller lam = closer to random walks)
    covariance   a prior on the shock variances, scaled by each variable's volatility
    constant     an essentially flat prior on the constants
    sum of coefficients (mu)   if a variable has stayed at its initial level, it is
                 expected to stay there: pushes towards unit roots without cointegration
    single unit root (delta)   if all variables have stayed at their initial levels,
                 they stay there: allows cointegration
    """
    n = Z.shape[1]
    k = n * p + 1
    y0 = Z[:p].mean(axis=0)              # average of the first p observations
    Yd, Xd = [], []

    y = np.zeros((n * p, n)); x = np.zeros((n * p, k))
    y[:n] = np.diag(sigma) / lam
    for l in range(p):
        x[l * n:(l + 1) * n, l * n:(l + 1) * n] = np.diag(sigma) * (l + 1) / lam
    Yd.append(y); Xd.append(x)

    Yd.append(np.diag(sigma)); Xd.append(np.zeros((n, k)))

    y = np.zeros((1, n)); x = np.zeros((1, k)); x[0, -1] = 1e-4
    Yd.append(y); Xd.append(x)

    Yd.append(np.diag(y0) / mu)
    x = np.zeros((n, k))
    for l in range(p):
        x[:, l * n:(l + 1) * n] = np.diag(y0) / mu
    Xd.append(x)

    x = np.zeros((1, k)); x[0, :n * p] = np.tile(y0, p) / delta; x[0, -1] = 1 / delta
    Yd.append(y0[None, :] / delta); Xd.append(x)
    return np.vstack(Yd), np.vstack(Xd)


def posterior(Y, X, Yd, Xd, scale):
    """Log marginal likelihood and the Normal-inverse-Wishart posterior.

    Every quarter's row is divided by its pandemic scale (heteroskedasticity). Returns
    (log marginal likelihood, X'X, posterior mean of the coefficients B, posterior scale
    matrix of the shock covariance, its degrees of freedom).
    """
    n, k, T, Td = Y.shape[1], X.shape[1], Y.shape[0], Yd.shape[0]
    Y = Y / scale[:, None]
    X = X / scale[:, None]
    nu0 = Td - k

    def least_squares(Ya, Xa):        # by QR: numerically smooth for the optimiser
        Q, R = np.linalg.qr(Xa)
        B = solve_triangular(R, Q.T @ Ya)
        E = Ya - Xa @ B
        return R.T @ R, B, E.T @ E, 2 * np.log(np.abs(np.diag(R))).sum()

    _, _, S_prior, logdet_X_prior = least_squares(Yd, Xd)
    XtX, B, S_post, logdet_X_post = least_squares(np.vstack([Yd, Y]), np.vstack([Xd, X]))
    logdet = lambda A: np.linalg.slogdet(A)[1]
    loglik = (-n * T / 2 * np.log(np.pi) + multigammaln((T + nu0) / 2, n) - multigammaln(nu0 / 2, n)
              - n / 2 * (logdet_X_post - logdet_X_prior)
              - (T + nu0) / 2 * logdet(S_post) + nu0 / 2 * logdet(S_prior)
              - n * np.log(scale).sum())
    return loglik, XtX, B, S_post, T + nu0


# ============================================================================ step 2: hyperparameters
class Hyper:
    def __init__(self, v: np.ndarray, converged: bool):
        self.lam, self.mu, self.delta = math.exp(v[0]), math.exp(v[1]), math.exp(v[2])
        if len(v) > 3:        # samples that include the pandemic
            self.pandemic = (math.exp(v[3]), math.exp(v[4]), math.exp(v[5]), 1 / (1 + math.exp(-v[6])))
        else:                 # earlier samples: no scaling
            self.pandemic = (1.0, 1.0, 1.0, 0.0)
        self.converged = converged


def _setup(data: pd.DataFrame):
    Z = data.to_numpy()
    p = S["lags"]
    Y, X = lagged(Z, p)
    quarters = data.index[p:]
    # volatility of each variable: standard deviation of its demeaned quarterly changes
    sigma = np.array([np.std(np.diff(Z[:, i]) - np.diff(Z[:, i]).mean(), ddof=1) for i in range(Z.shape[1])])
    return Z, p, Y, X, quarters, sigma


def covers_pandemic(quarters) -> bool:
    """The pandemic scaling is estimated only when the sample has quarters before 2020
    and the first three pandemic quarters; otherwise every scale is 1."""
    return quarters.min() < PANDEMIC and quarters.max() >= PANDEMIC + 2


def fit_hyperparameters(data: pd.DataFrame) -> Hyper:
    """Maximise the log marginal likelihood over (log lambda, log mu, log delta,
    log s0, log s1, log s2, logit rho), within bounds; L-BFGS-B, then Powell if it fails."""
    Z, p, Y, X, quarters, sigma = _setup(data)

    def minus_loglik(v):
        h = Hyper(v, True)
        Yd, Xd = prior_dummies(Z, sigma, p, h.lam, h.mu, h.delta)
        try:
            ll = posterior(Y, X, Yd, Xd, pandemic_scale(quarters, h.pandemic))[0]
        except np.linalg.LinAlgError:
            return 1e10
        return -ll if np.isfinite(ll) else 1e10

    start = [math.log(0.2), 0.0, 0.0]
    bounds = [(math.log(1e-3), math.log(10))] * 3
    if covers_pandemic(quarters):
        start += [math.log(3), math.log(2), math.log(1.5), 0.0]
        bounds += [(0, math.log(50))] * 3 + [(-5, 5)]
    res = optimize.minimize(minus_loglik, start, method="L-BFGS-B", bounds=bounds,
                            options={"ftol": 1e-13, "gtol": 1e-7, "eps": 1e-6, "maxiter": 3000})
    if not res.success:
        alt = optimize.minimize(minus_loglik, res.x, method="Powell", bounds=bounds,
                                options={"xtol": 1e-6, "ftol": 1e-10, "maxfev": 40000})
        if alt.fun < res.fun:
            res = alt
    return Hyper(res.x, bool(res.success))


# ============================================================================ step 3: simulate
def draw_unpublished(tail: np.ndarray, holes: np.ndarray, B: np.ndarray, Sigma: np.ndarray,
                     scale: np.ndarray, p: int, rng) -> np.ndarray:
    """The last rows of the data with the unpublished entries (holes, True) redrawn: each
    quarter in turn, from the VAR's normal distribution given the quarters before it and
    the entries that are published for that quarter. The first p rows have no holes.
    (Entries published for a later quarter are not used for an earlier one.)"""
    out = tail.copy()
    for t in range(p, len(out)):
        u, o = np.flatnonzero(holes[t]), np.flatnonzero(~holes[t])
        if not u.size:
            continue
        mean = np.concatenate([out[t - l - 1] for l in range(p)] + [[1.0]]) @ B
        S_ = scale[t] ** 2 * Sigma
        gain = np.linalg.solve(S_[np.ix_(o, o)], S_[np.ix_(o, u)]).T
        cov = S_[np.ix_(u, u)] - gain @ S_[np.ix_(o, u)]
        out[t, u] = (mean[u] + gain @ (out[t, o] - mean[o])
                     + np.linalg.cholesky((cov + cov.T) / 2) @ rng.standard_normal(u.size))
    return out


def simulate_paths(data: pd.DataFrame, hyper: Hyper, unpublished: dict[str, int] | None = None) -> np.ndarray:
    """Posterior predictive paths, shape (draws, horizon, variables), in log levels.

    For each draw: a shock covariance Sigma from the inverse Wishart, coefficients B
    from the matrix normal given Sigma, then the VAR is iterated forward with random
    shocks (scaled by the pandemic scale of each future quarter, which has nearly
    decayed to 1). The random numbers come from one seeded generator, in a fixed order,
    so the forecast is exactly reproducible.

    unpublished: {variable: number of last quarters not published at the origin}. Their
    AR(1) extensions enter the estimation, but each path starts from its own draw of them,
    so the bands include this uncertainty."""
    Z, p, Y, X, quarters, sigma = _setup(data)
    Yd, Xd = prior_dummies(Z, sigma, p, hyper.lam, hyper.mu, hyper.delta)
    _, XtX, B, S_post, dof = posterior(Y, X, Yd, Xd, pandemic_scale(quarters, hyper.pandemic))

    draws, n, k = S["posterior_draws"], Z.shape[1], X.shape[1]
    rng = np.random.default_rng(S["random_seed"])
    Sigmas = invwishart.rvs(df=dof, scale=S_post, size=draws, random_state=rng)
    XtX_inv = np.linalg.inv(XtX)
    chol_XtX_inv = np.linalg.cholesky((XtX_inv + XtX_inv.T) / 2)
    future = C.forecast_quarters(data.index[-1])
    future_scale = pandemic_scale(future, hyper.pandemic)

    late = max((unpublished or {}).values(), default=0)
    tail, holes = Z[-p - late:], np.zeros((p + late, n), dtype=bool)
    for name, quarters_missing in (unpublished or {}).items():
        holes[-quarters_missing:, data.columns.get_loc(name)] = True
    tail_scale = pandemic_scale(data.index[-p - late:], hyper.pandemic)
    rng_late = np.random.default_rng([S["random_seed"], 1])     # its own stream: the other draws stay the same

    paths = np.empty((draws, len(future), n))
    for d in range(draws):
        chol_Sigma = np.linalg.cholesky(Sigmas[d])
        B_d = B + chol_XtX_inv @ rng.standard_normal((k, n)) @ chol_Sigma.T
        recent = list(draw_unpublished(tail, holes, B_d, Sigmas[d], tail_scale, p, rng_late)[-p:])
        for h in range(len(future)):
            x = np.concatenate([recent[-l - 1] for l in range(p)] + [[1.0]])
            z = x @ B_d + future_scale[h] * (chol_Sigma @ rng.standard_normal(n))
            recent.append(z)
            paths[d, h] = z
    return paths


if __name__ == "__main__":
    main()
