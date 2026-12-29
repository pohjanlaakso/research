"""Posterior of the Finland DSGE: priors, likelihood, mode, random-walk Metropolis chains
and their convergence statistic. Same methods as dsge/estimate.py, for findsge's
parameter list, with a faster filter, several chains and a proposal learnt from a pilot."""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

import numpy as np
from scipy import optimize, stats
from scipy.linalg import solve_triangular

from findsge import dataset as Da
from findsge import model as Mo

BURN = 4      # first quarters left out of the likelihood (they only locate the initial state)
LO = np.array([P[4] for P in Mo.PARAMS])
HI = np.array([P[5] for P in Mo.PARAMS])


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


def log_prior(theta) -> float:
    return float(sum(_prior_logpdf(*P[:6], x) for P, x in zip(Mo.PARAMS, theta)))


def prior_mean() -> np.ndarray:
    return np.array([P[2] for P in Mo.PARAMS])


def to_u(theta):
    z = (theta - LO) / (HI - LO)
    return np.log(z / (1 - z))


def from_u(u):
    return LO + (HI - LO) / (1 + np.exp(-u))


def _logjac(u):
    # log of (HI-LO) z (1-z), written to avoid overflow for large |u|
    return float(np.sum(np.log(HI - LO) - np.logaddexp(0, u) - np.logaddexp(0, -u)))


def loglik_lagged(A, B, D, G, P0, Q, Y, burn: int) -> float:
    """Gaussian log likelihood of k(t) = A k(t-1) + B e(t), y(t) = D k(t-1) + G e(t),
    e ~ N(0, Q), missing entries of Y NaN; k(-1) has mean zero and covariance P0. Equals
    dsge.kalman.kfilter on the full system (tested)."""
    BQ, GQ = B @ Q, G @ Q
    BQB, BQG, GQG = BQ @ B.T, BQ @ G.T, GQ @ G.T
    a, P, ll = np.zeros(len(A)), P0, 0.0
    seen = ~np.isnan(Y)
    for t in range(len(Y)):
        ix = np.flatnonzero(seen[t])
        AP = A @ P
        P1 = AP @ A.T + BQB
        a1 = A @ a
        if ix.size:
            Dt = D if ix.size == Y.shape[1] else D[ix]
            g = GQG if ix.size == Y.shape[1] else GQG[np.ix_(ix, ix)]
            c = BQG if ix.size == Y.shape[1] else BQG[:, ix]
            F = Dt @ P @ Dt.T + g
            L = np.linalg.cholesky((F + F.T) / 2)
            W = solve_triangular(L, np.column_stack([(AP @ Dt.T + c).T, Y[t, ix] - Dt @ a]),
                                 lower=True, check_finite=False)
            e = W[:, -1]
            if t >= burn:
                ll -= 0.5 * (ix.size * np.log(2 * np.pi) + e @ e) + np.log(np.diag(L)).sum()
            W = W[:, :-1]
            a1 = a1 + W.T @ e
            P1 = P1 - W.T @ W
        a, P = a1, (P1 + P1.T) / 2
    return float(ll)


class Posterior:
    def __init__(self, ds: Da.Dataset):
        self.ds, self.obs_names = ds, list(ds.obs.columns)
        self.Y = ds.obs.to_numpy()
        f = ds.obs[Da.FOREIGN]
        ok = np.flatnonzero(f.notna().all(axis=1).to_numpy())
        if len(ok) != ok[-1] - ok[0] + 1:
            raise ValueError("foreign series have missing quarters inside the sample")
        self.fv = Mo.foreign_var(f.to_numpy()[ok])

    def ss(self, theta) -> Mo.StateSpace:
        return Mo.state_space(Mo.unpack(theta), self.ds.calib, self.fv, self.obs_names)

    def loglik(self, theta) -> float:
        try:
            s = self.ss(theta)
            return loglik_lagged(*s.lagged(), s.Q, self.Y, BURN)
        except (Mo.NoSolution, np.linalg.LinAlgError, ValueError):
            return -np.inf

    def logpost(self, theta) -> float:
        lp = log_prior(theta)
        if not np.isfinite(lp):
            return -np.inf
        ll = self.loglik(theta)
        return lp + ll if np.isfinite(ll) else -np.inf

    def logpost_u(self, u) -> float:
        v = self.logpost(from_u(u))
        return v + _logjac(u) if np.isfinite(v) else -np.inf


def start_point() -> np.ndarray:
    """Where the mode search starts: prior means, but sticky prices and noisier shocks,
    because fully flexible starting prices put the search in a far, flat region. The
    search result does not use these values otherwise."""
    th = dict(zip(Mo.NAMES, prior_mean()))
    for k in th:
        if k.startswith("xi_"):
            th[k] = 0.85
        elif k.startswith("sd_"):
            th[k] = 0.02
    return np.array([th[k] for k in Mo.NAMES])


def mode(post: Posterior, start=None, rounds: int = 6, maxiter: int = 300):
    """Mode of the posterior density in the transformed parameters (Jacobian included, as
    in the sampler): L-BFGS-B, restarted with a fresh curvature estimate until a restart
    gains less than 0.01 (an error if none does). The gradient step is 1e-4 because the likelihood carries
    rounding noise of about 1e-6 from the near-diffuse initial state."""
    u = to_u(start_point() if start is None else np.asarray(start))

    def f(u):
        v = post.logpost_u(u)
        return -v if np.isfinite(v) else 1e6
    best = f(u)
    if best >= 1e6:
        raise RuntimeError("posterior not finite at the start of the mode search")
    for _ in range(rounds):
        r = optimize.minimize(f, u, method="L-BFGS-B", bounds=[(-12, 12)] * len(u),
                              options={"maxiter": maxiter, "maxfun": 10 ** 6, "eps": 1e-4})
        gain, u, best = best - r.fun, r.x, r.fun
        if gain < 0.01:
            break
    else:
        raise RuntimeError(f"mode search still gaining {gain:.3f} after {rounds} rounds")
    return from_u(u), -best


def best_mode(post, **fixed_start):
    """The higher of the modes found from start_point and from the same point with slow import
    buyers: at some origins the posterior has both. fixed_start sets starting values by name."""
    starts = []
    for extra in ({}, {"rho_qm": 0.95}):
        th = start_point()
        for k, v in (extra | fixed_start).items():
            th[Mo.NAMES.index(k)] = v
        starts.append(th)
    return max((mode(post, s) for s in starts), key=lambda r: r[1])


def hessian_u(post: Posterior, theta, h: float = 1e-2) -> np.ndarray:
    """Numerical Hessian of minus the sampler's log density at the mode (proposal only)."""
    u0, k = to_u(theta), len(theta)

    def f(d):
        v = post.logpost_u(u0 + d)
        if not np.isfinite(v):
            raise ValueError("posterior not finite next to the mode")
        return -v
    E, Hs = np.eye(k) * h, np.zeros((k, k))
    for i in range(k):
        for j in range(i, k):
            Hs[i, j] = Hs[j, i] = (f(E[i] + E[j]) - f(E[i] - E[j]) - f(E[j] - E[i]) + f(-E[i] - E[j])) / (4 * h * h)
    return Hs


def rwmh(post: Posterior, u0, L, draws: int, seed, thin: int = 1):
    """Random-walk Metropolis in the transformed parameters; L is the proposal's Cholesky
    factor. Returns the kept draws (transformed), and the acceptance rate."""
    rng = np.random.default_rng(seed)
    u, lp, out, acc = np.array(u0, float), post.logpost_u(u0), [], 0
    for d in range(draws):
        cand = u + L @ rng.standard_normal(len(u))
        lc = post.logpost_u(cand)
        if np.log(rng.uniform()) < lc - lp:
            u, lp, acc = cand, lc, acc + 1
        if (d + 1) % thin == 0:
            out.append(u.copy())
    return np.array(out), acc / draws


def split_rhat(chains: np.ndarray) -> np.ndarray:
    """Split R-hat per parameter for chains of shape (chains, draws, parameters)."""
    n = chains.shape[1] // 2
    c = np.concatenate([chains[:, :n], chains[:, n:2 * n]])
    W = c.var(axis=1, ddof=1).mean(axis=0)
    B = n * c.mean(axis=1).var(axis=0, ddof=1)
    return np.sqrt(((n - 1) / n * W + B / n) / W)


def effective_draws(chains: np.ndarray) -> np.ndarray:
    """Effective number of independent draws per parameter, chains (chains, draws,
    parameters): autocorrelations averaged over chains, summed in pairs while positive."""
    m, n, k = chains.shape
    out = np.empty(k)
    for j in range(k):
        c = chains[:, :, j]
        W, means = c.var(axis=1, ddof=1).mean(), c.mean(axis=1)
        var = (n - 1) / n * W + means.var(ddof=1)
        f = np.fft.rfft(c - means[:, None], 2 * n, axis=1)
        acov = np.fft.irfft(np.abs(f) ** 2, axis=1)[:, :n].mean(axis=0) / n
        rho, total, t = 1 - (W - acov) / var, 1.0, 1
        while t + 1 < n and rho[t] + rho[t + 1] > 0:
            total += 2 * (rho[t] + rho[t + 1])
            t += 2
        out[j] = min(m * n, m * n / total)
    return out


FLAT = 0.05          # smallest curvature used: a standard deviation of 4.5 in the transformed parameters


def proposal_cov(H: np.ndarray) -> np.ndarray:
    """Inverse Hessian, with eigenvalues below FLAT raised to it."""
    w, V = np.linalg.eigh(H)
    return V @ np.diag(1 / np.maximum(w, FLAT)) @ V.T


def normal_draws(post: Posterior, theta, n: int, seed) -> tuple[np.ndarray, int]:
    """n parameter draws from the normal approximation to the posterior at its mode, in the
    transformed parameters; draws without a model solution are replaced. Also the number of
    directions flatter than FLAT, in which the spread of the draws is set by that floor."""
    H = hessian_u(post, theta)
    flat = int((np.linalg.eigvalsh(H) < FLAT).sum())
    L, u0 = np.linalg.cholesky(proposal_cov(H)), to_u(theta)
    rng, out = np.random.default_rng(seed), []
    for _ in range(20 * n):
        u = u0 + L @ rng.standard_normal(len(u0))
        if np.isfinite(post.logpost_u(u)):
            out.append(from_u(u))
            if len(out) == n:
                return np.array(out), flat
    raise RuntimeError("too few parameter draws with a model solution")


@dataclass(frozen=True)
class Sampler:
    """Settings of the Metropolis sampler (draws per chain)."""
    seed: int
    chains: int = 4
    pilot: int = 1500             # per attempt at tuning the step size
    learn: int = 20000            # pilot run that learns the proposal covariance
    draws: int = 150000
    burn: int = 10000
    thin: int = 50


def _tuned(post, u, L, sp: Sampler, key) -> tuple[np.ndarray, float]:
    """Step size with 18-35% acceptance, tuned on discarded draws."""
    scale = 2.38 / np.sqrt(len(u))
    for r in range(12):
        kept, acc = rwmh(post, u, L * scale, sp.pilot, [sp.seed, *key, r])
        u = kept[-1]
        if 0.18 <= acc <= 0.35:
            return u, scale
        scale *= np.exp(np.clip(2 * (acc - 0.25), -0.7, 0.7))
    raise RuntimeError("pilot runs did not reach 18-35% acceptance")


def _learn(args):
    ds, k, u0, C, sp = args
    post, L, rng = Posterior(ds), np.linalg.cholesky(C), np.random.default_rng([sp.seed, k, 0])
    while True:                   # dispersed start: twice the approximate posterior spread
        u = u0 + 2 * L @ rng.standard_normal(len(u0))
        if np.isfinite(post.logpost_u(u)):
            break
    u, scale = _tuned(post, u, L, sp, (k, 1))
    return rwmh(post, u, L * scale, sp.learn, [sp.seed, k, 2], thin=5)[0]


def _chain(args):
    ds, k, u, C, sp = args
    post, L = Posterior(ds), np.linalg.cholesky(C)
    u, scale = _tuned(post, u, L, sp, (k, 3))
    kept, acc = rwmh(post, u, L * scale, sp.draws, [sp.seed, k, 4], thin=sp.thin)
    print(f"chain {k}: scale {scale:.3f} acceptance {acc:.3f}", flush=True)
    return kept[sp.burn // sp.thin:], acc


def sample(ds: Da.Dataset, theta, sp: Sampler) -> dict:
    """Posterior draws from sp.chains Metropolis chains started around the mode theta. A
    pilot run of every chain (discarded) gives the proposal covariance of the main run."""
    u0, C = to_u(theta), proposal_cov(hessian_u(Posterior(ds), theta))
    with ProcessPoolExecutor(sp.chains) as ex:
        pilots = list(ex.map(_learn, [(ds, k, u0, C, sp) for k in range(sp.chains)]))
        half = np.concatenate([p[len(p) // 2:] for p in pilots])
        C = np.cov(half.T) + 1e-8 * np.eye(len(u0))
        print("pilot runs done", flush=True)
        res = list(ex.map(_chain, [(ds, k, pilots[k][-1], C, sp) for k in range(sp.chains)]))
    U = np.array([r[0] for r in res])
    return {"draws": from_u(U), "rhat": split_rhat(U), "ess": effective_draws(U),
            "acceptance": np.array([r[1] for r in res])}
