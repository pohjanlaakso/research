"""Posterior of the trade DSGE: priors, likelihood, mode and random-walk Metropolis."""
from __future__ import annotations

import numpy as np
from scipy import optimize, stats

from dsge import model as Mo
from dsge.kalman import kfilter
from dsge.linear import NoSolution

BURN = 4      # quarters left out of the likelihood (approximate diffuse start)


def _prior_logpdf(name, kind, m, s, lo, hi, x) -> float:
    if not (lo < x < hi):
        return -np.inf
    if kind == "gamma":
        k, th = (m / s) ** 2, s ** 2 / m
        return stats.gamma.logpdf(x, k, scale=th)
    if kind == "beta":
        a = m * (m * (1 - m) / s ** 2 - 1)
        b = (1 - m) * (m * (1 - m) / s ** 2 - 1)
        return stats.beta.logpdf(x, a, b)
    if kind == "invgamma":   # inverse gamma on the standard deviation, mean m, sd s
        a = 2 + (m / s) ** 2
        return stats.invgamma.logpdf(x, a, scale=m * (a - 1))
    raise ValueError(kind)


def log_prior(theta: np.ndarray) -> float:
    return float(sum(_prior_logpdf(*P, x) for P, x in zip(Mo.PARAMS, theta)))


class Posterior:
    def __init__(self, ds):
        self.ds = ds
        self.obs_names = list(ds.obs.columns)
        self.Y = ds.obs.to_numpy()
        f = ds.obs[["ystar", "pcx_usd", "pmx_usd", "pe_usd", "e", "i"]]
        ok = f.notna().all(axis=1).to_numpy()
        first, last = ok.argmax(), len(ok) - ok[::-1].argmax()
        if not ok[first:last].all():                # AR(1) pairs must not span a gap
            raise ValueError("foreign series have missing quarters inside the sample")
        fd = f.to_numpy()[first:last]
        self.fv = Mo.foreign_var(fd)

    def loglik(self, theta: np.ndarray) -> float:
        try:
            ss = Mo.state_space(Mo.unpack(theta), self.ds.calib, self.fv, self.obs_names)
        except (NoSolution, np.linalg.LinAlgError, ValueError):
            return -np.inf
        return kfilter(ss.T, ss.R, ss.Q, ss.Z, ss.H, self.Y, ss.P0, burn=BURN).loglik

    def logpost(self, theta: np.ndarray) -> float:
        lp = log_prior(theta)
        if not np.isfinite(lp):
            return -np.inf
        ll = self.loglik(theta)
        return lp + ll if np.isfinite(ll) else -np.inf


# unconstrained transform for the optimiser and the sampler
LO = np.array([P[4] for P in Mo.PARAMS])
HI = np.array([P[5] for P in Mo.PARAMS])


def to_u(theta):
    z = (theta - LO) / (HI - LO)
    return np.log(z / (1 - z))


def from_u(u):
    return LO + (HI - LO) / (1 + np.exp(-u))


def _logjac(u):
    z = 1 / (1 + np.exp(-u))
    return float(np.sum(np.log((HI - LO) * z * (1 - z))))


def prior_mean() -> np.ndarray:
    return np.array([P[2] for P in Mo.PARAMS])


def mode(post: Posterior, start: np.ndarray | None = None, maxiter: int = 4000):
    u0 = to_u(prior_mean() if start is None else start)

    def f(u):
        v = post.logpost(from_u(u))
        return 1e10 if not np.isfinite(v) else -v
    res = optimize.minimize(f, u0, method="Nelder-Mead",
                            options={"maxiter": maxiter, "xatol": 1e-5, "fatol": 1e-4, "adaptive": True})
    res = optimize.minimize(f, res.x, method="L-BFGS-B", options={"maxiter": 500})
    return from_u(res.x), -res.fun, res


def hessian_u(post: Posterior, theta: np.ndarray, h: float = 1e-3) -> np.ndarray:
    """Numerical Hessian of minus the log posterior in the unconstrained space, the
    objective mode() minimises, so it is taken at its stationary point. Used only as the
    proposal covariance of the sampler (whose target includes the Jacobian)."""
    u0 = to_u(theta)

    def f(u):
        return -post.logpost(from_u(u))
    k = len(u0)
    Hs = np.zeros((k, k))
    f0 = f(u0)
    for i in range(k):
        for j in range(i, k):
            ei = np.zeros(k); ei[i] = h
            ej = np.zeros(k); ej[j] = h
            v = (f(u0 + ei + ej) - f(u0 + ei - ej) - f(u0 - ei + ej) + f(u0 - ei - ej)) / (4 * h * h)
            Hs[i, j] = Hs[j, i] = v
    return Hs


def rwmh(post: Posterior, theta0: np.ndarray, cov_u: np.ndarray, draws: int, seed: int,
         scale: float = 0.3, thin: int = 1):
    """Random-walk Metropolis in the unconstrained space (log posterior + Jacobian)."""
    rng = np.random.default_rng(seed)
    u = to_u(theta0)
    lp = post.logpost(from_u(u)) + _logjac(u)
    L = np.linalg.cholesky(cov_u * scale ** 2)
    out, acc = [], 0
    for d in range(draws):
        cand = u + L @ rng.standard_normal(len(u))
        lc = post.logpost(from_u(cand))
        if np.isfinite(lc):
            lc += _logjac(cand)
            if np.log(rng.uniform()) < lc - lp:
                u, lp, acc = cand, lc, acc + 1
        if d % thin == 0:
            out.append(from_u(u))
    return np.array(out), acc / draws
