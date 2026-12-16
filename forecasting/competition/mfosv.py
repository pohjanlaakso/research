"""Round six: a BVAR with outlier-augmented stochastic volatility (SVO), at monthly
frequency with latent months for the quarterly series (MF-OSV) or at quarterly frequency
(Q-OSV). Specification: forecasting/competition/settings_r6.toml [models.MF-OSV],
[models.Q-OSV]; sources notes/evidence/round6-sources.md.

Model (n variables, p lags, months or quarters t):
    z_t = A x_t + u_t,  x_t = (z_{t-1}', ..., z_{t-p}', 1)',  u_t = B^{-1} D_t e_t,  e_t ~ N(0, I)
    D_t = diag(o_it exp(h_it / 2)),  h_it = h_i,t-1 + N(0, phi_i),
    o_it = 1 w.p. 1 - p_i, otherwise uniform on the grid 2, 3, ..., 20.
Observations: a monthly series is z itself where published; a quarterly series is the mean
of its three monthly log levels, observed in the quarter's third month (with a tiny
measurement error, see AGG_NOISE). Everything else is latent and drawn in the sampler.

Gibbs sweep: (1) latent months: precision-based draw from the banded Gaussian of all
missing values given the parameters; (2) reduced-form A row by row from its full
conditional (each row enters every structural equation j >= i); (3) B; (4) outliers o;
(5) mixture indicators and log volatilities h (Kim-Shephard-Chib 7-component mixture, the
table quoted in notes/evidence/round6-sources.md, precision-based draw); (6) phi; (7) p;
(8) lambda, mu, delta by random-walk Metropolis on the log scale.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import scipy.sparse as sp
from scipy import linalg as sl
from scipy import stats

# Kim, Shephard and Chib (1998) 7-component normal mixture for log chi2(1): probability,
# mean (to be shifted by -1.2704) and variance, as printed (4 decimals) in ECB WP 1167,
# table 1 (notes/evidence/round6-sources.md). Probabilities renormalised to sum to one.
KSC = np.array([[0.0073, -10.1300, 5.7960], [0.1056, -3.9728, 2.6137], [0.0000, -8.5669, 5.1795],
                [0.0440, 2.7779, 0.1674], [0.3400, 0.6194, 0.6401], [0.2457, 1.7952, 0.3402],
                [0.2575, -1.0882, 1.2626]])
KSC_Q = KSC[:, 0] / KSC[:, 0].sum()
KSC_M = KSC[:, 1] - 1.2704
KSC_V = KSC[:, 2]
OGRID = np.arange(2.0, 21.0)         # outlier scales: U(2, 20) discretised on the integers
LOGE2_OFFSET = 1e-10                 # log(e^2 + offset): guards log(0) only (residuals ~1e-2)
AGG_NOISE = 1e-4                     # sd of the quarterly-average measurement error, x the series' scale
CONST_SD = 100.0


def gamma_mode_sd(mode: float, sd: float) -> tuple[float, float]:
    """Shape k and scale t of the Gamma with the given mode and sd (k > 1)."""
    r = (mode / sd) ** 2
    k = (2 + r + math.sqrt((2 + r) ** 2 - 4)) / 2
    return k, mode / (k - 1)


@dataclass
class Prior:
    lam: tuple = (0.2, 0.4)          # Gamma mode, sd (GLP via ECB WP 2132)
    mu: tuple = (1.0, 1.0)
    delta: tuple = (1.0, 1.0)        # our choice, as mu (flagged in settings_r6.toml)
    b_var: float = 10.0
    phi_mean: float = 0.035          # Cleveland Fed WP 1227: mean 0.035, 5 degrees of freedom
    phi_df: float = 5.0
    h0_var: float = 4.0
    p_ab: tuple = (2.5, 117.5)       # Cleveland Fed WP 2102r, monthly


@dataclass
class Result:
    paths: np.ndarray                # kept x horizon x n: z for the horizon periods
    info: dict = field(default_factory=dict)


def _ar1_sd(x: np.ndarray) -> float:
    x = x[~np.isnan(x)]
    X = np.column_stack([np.ones(len(x) - 1), x[:-1]])
    b = np.linalg.lstsq(X, x[1:], rcond=None)[0]
    e = x[1:] - X @ b
    return float(np.sqrt(e @ e / (len(e) - 2)))


def lagmat(Z: np.ndarray, p: int) -> tuple[np.ndarray, np.ndarray]:
    """Y = Z[p:], X = (lag 1, ..., lag p, 1), as models._lag."""
    T = Z.shape[0]
    X = np.hstack([Z[p - l - 1:T - l - 1] for l in range(p)] + [np.ones((T - p, 1))])
    return Z[p:], X


class OSVBVAR:
    """Sampler for one origin. Y: (T, n) observations, NaN = not observed; is_q[i] marks
    a quarterly series (Y holds its quarterly value in the quarter's third period, NaN
    elsewhere; only meaningful with monthly periods). The first p periods are initial
    conditions and must be complete after `init_fill`. scale: per-variable s_i of the
    Minnesota prior; ybar: per-variable level for the long-run dummies."""

    def __init__(self, Y: np.ndarray, is_q: np.ndarray, p: int, scale: np.ndarray, ybar: np.ndarray,
                 prior: Prior, seed: int, q_scale: np.ndarray | None = None):
        self.Yobs = np.asarray(Y, float)
        self.T, self.n = self.Yobs.shape
        self.is_q = np.asarray(is_q, bool)
        self.p = p
        self.k = self.n * p + 1
        self.s = np.asarray(scale, float)
        self.ybar = np.asarray(ybar, float)
        self.pr = prior
        self.rng = np.random.default_rng(seed)
        self.q_scale = self.s * math.sqrt(3) if q_scale is None else np.asarray(q_scale, float)
        self._setup_obs()

    # ------------------------------------------------------------------ data layout
    def _setup_obs(self):
        T, n, p = self.T, self.n, self.p
        Z = np.where(self.is_q[None, :], np.nan, self.Yobs)
        # quarterly series: flat start (every month of a quarter = the quarterly value)
        for i in np.where(self.is_q)[0]:
            for t in range(2, T, 3):
                if not np.isnan(self.Yobs[t, i]):
                    Z[t - 2:t + 1, i] = self.Yobs[t, i]
        # anything still missing: carry the last value forward (backward at the start)
        for i in range(n):
            col = Z[:, i]
            idx = np.where(~np.isnan(col))[0]
            if len(idx) == 0:
                raise ValueError(f"variable {i} has no observation")
            col[:idx[0]] = col[idx[0]]
            for t in range(idx[0] + 1, T):
                if np.isnan(col[t]):
                    col[t] = col[t - 1]
        if np.isnan(Z[:p]).any():
            raise ValueError("initial conditions incomplete")
        self.Z = Z
        # free region t >= p: observed mask (monthly series published there)
        free = np.zeros((T - p, n), bool)
        for i in range(n):
            if not self.is_q[i]:
                free[:, i] = ~np.isnan(self.Yobs[p:, i])
        self.obs_mask = free.reshape(-1)                 # index t * n + i over free periods
        self.miss_idx = np.where(~self.obs_mask)[0]
        self.obs_idx = np.where(self.obs_mask)[0]
        # quarterly aggregation rows on the missing vector
        pos = -np.ones((T - p) * n, int)
        pos[self.miss_idx] = np.arange(len(self.miss_idx))
        rows, cols, vals, yq, w = [], [], [], [], []
        r = 0
        for i in np.where(self.is_q)[0]:
            for t in range(p + 2, T, 3):
                if (t - p) % 3 != 2 or np.isnan(self.Yobs[t, i]):
                    continue
                for d in range(3):
                    rows.append(r); cols.append(pos[(t - d - p) * n + i]); vals.append(1 / 3)
                yq.append(self.Yobs[t, i]); w.append(1 / (AGG_NOISE * self.q_scale[i]) ** 2)
                r += 1
        if self.is_q.any() and (p % 3 != 0):
            raise ValueError("with quarterly series p must be a multiple of 3 (quarter-aligned start)")
        self.Agg = sp.csr_matrix((vals, (rows, cols)), shape=(r, len(self.miss_idx)))
        self.yq = np.array(yq)
        self.wq = np.array(w)

    # ------------------------------------------------------------------ prior pieces
    def _lr_pieces(self):
        """Long-run dummies at mu = delta = 1: sum of coefficients (rows r: y = ybar_r on
        variable r, x = ybar_r on every lag of r) and single unit root (y = ybar, x =
        (ybar on every lag, 1)); their cross-products scale with 1/mu^2 and 1/delta^2."""
        n, p, k, yb = self.n, self.p, self.k, self.ybar
        Xs = np.zeros((n, k))
        for l in range(p):
            Xs[:, l * n:(l + 1) * n] = np.diag(yb)
        xu = np.concatenate([np.tile(yb, p), [1.0]])
        self._Gs, self._Gu = Xs.T @ Xs, np.outer(xu, xu)
        self._ls = Xs.T * yb[None, :]                    # column i: Xs' ys(i), ys(i) = ybar_i e_i
        self._lu = np.outer(xu, yb)                      # column i: xu * ybar_i
        self._lagpow = np.concatenate([np.repeat((np.arange(p) + 1.0) ** 2, n), [np.nan]])

    def _prior_row(self, i: int, lam: float, mu: float, dl: float) -> tuple[np.ndarray, np.ndarray]:
        """Precision P0 and P0 * mean of row i of A (Minnesota + long-run dummies)."""
        n, p, k, s = self.n, self.p, self.k, self.s
        if not hasattr(self, "_Gs"):
            self._lr_pieces()
        var = (lam ** 2) * s[i] ** 2 / (self._lagpow * np.append(np.tile(s ** 2, p), 1.0))
        var[-1] = CONST_SD ** 2
        P0 = np.diag(1 / var) + (self._Gs / mu ** 2 + self._Gu / dl ** 2) / s[i] ** 2
        lin = (self._ls[:, i] / mu ** 2 + self._lu[:, i] / dl ** 2) / s[i] ** 2
        lin[i] += 1 / var[i]                             # own first lag centred on one
        return P0, lin

    def _log_prior_A(self, A: np.ndarray, lam, mu, dl) -> float:
        out = 0.0
        for i in range(self.n):
            P0, lin = self._prior_row(i, lam, mu, dl)
            c = sl.cho_factor(P0)
            mean = sl.cho_solve(c, lin)
            d = A[i] - mean
            out += np.log(np.diag(c[0])).sum() - 0.5 * d @ P0 @ d
        return out

    def _log_hyper(self, v: np.ndarray) -> float:
        out = 0.0
        for x, (mo, sd) in zip(np.exp(v), (self.pr.lam, self.pr.mu, self.pr.delta)):
            kk, tt = gamma_mode_sd(mo, sd)
            out += stats.gamma.logpdf(x, a=kk, scale=tt) + math.log(x)   # + log-Jacobian
        return out

    # ------------------------------------------------------------------ Gibbs blocks
    def _band_system(self, A, B, d2):
        """Banded precision (upper form, bandwidth u = n(p + 1) - 1) and linear term of the
        stacked free-region z: H z = kappa + u with H[r, t] = H_{r-t} (H_0 = I,
        H_a = -A_a), so P[t, t+d] = sum_{a=d..p} H_a' S_{t+a} H_{a-d} over t + a < Tf,
        S_r = B' diag(1 / d2_r) B, and g = H' S kappa."""
        T, n, p = self.T, self.n, self.p
        Tf = T - p
        Hs = [np.eye(n)] + [-A[:, l * n:(l + 1) * n] for l in range(p)]
        S = np.einsum("ji,tj,jk->tik", B, 1 / d2, B)
        kappa = np.tile(A[:, -1], (Tf, 1))
        Zi = self.Z[:p]
        for t in range(min(p, Tf)):
            for l in range(t + 1, p + 1):                 # lag l of free period t is initial period p + t - l
                kappa[t] += A[:, (l - 1) * n:l * n] @ Zi[p + t - l]
        w = np.einsum("tij,tj->ti", S, kappa)
        g = np.zeros((Tf, n))
        for a in range(min(p + 1, Tf)):
            g[:Tf - a] += w[a:] @ Hs[a]                   # H_a' w_{t+a}
        u = n * (p + 1) - 1
        ab = np.zeros((u + 1, Tf * n))
        for d in range(min(p + 1, Tf)):
            Pd = np.zeros((Tf - d, n, n))
            for a in range(d, min(p + 1, Tf)):
                Pd[:Tf - a] += np.matmul(np.matmul(Hs[a].T, S[a:]), Hs[a - d])
            rows, cols, keep = self._band_index(Tf, d)
            ab[u + rows - cols, cols] = Pd.reshape(-1)[keep]
        return ab, g.reshape(-1), u

    def _band_index(self, Tf, d):
        key = (Tf, d)
        if not hasattr(self, "_bidx"):
            self._bidx = {}
        if key not in self._bidx:
            n = self.n
            t = np.arange(Tf - d)
            i1, i2 = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
            rows = (t[:, None, None] * n + i1[None]).reshape(-1)
            cols = ((t[:, None, None] + d) * n + i2[None]).reshape(-1)
            keep = rows <= cols
            self._bidx[key] = (rows[keep], cols[keep], keep)
        return self._bidx[key]

    @staticmethod
    def _band_matvec(ab, u, x):
        """Symmetric banded (upper form) matrix times x."""
        y = ab[u] * x
        for k in range(1, u + 1):
            v = ab[u - k, k:]                             # entries (j - k, j)
            y[:-k] += v * x[k:]
            y[k:] += v * x[:-k]
        return y

    def _sub_index(self, u):
        """Map of the missing-by-missing submatrix into its own banded form."""
        if getattr(self, "_sub", None) is not None and self._sub[0] == u:
            return self._sub[1:]
        Ms = self.miss_idx
        parts, us = [], 0
        for dd in range(0, len(Ms)):
            j = np.arange(dd, len(Ms))
            D = Ms[j] - Ms[j - dd]
            ok = D <= u
            if not ok.any():
                break
            us = dd
            parts.append((dd, j[ok], u - D[ok], Ms[j[ok]]))
        # aggregation pairs (a <= b) of each row
        A = self.Agg.tocsr()
        ar, ac, aw = [], [], []
        for r in range(A.shape[0]):
            cs = np.sort(A.indices[A.indptr[r]:A.indptr[r + 1]])
            for x in range(len(cs)):
                for y in range(x, len(cs)):
                    ar.append(cs[x]); ac.append(cs[y]); aw.append(self.wq[r] / 9.0)
        self._sub = (u, us, parts, np.array(ar, int), np.array(ac, int), np.array(aw))
        return self._sub[1:]

    def _draw_latent(self, A, B, d2):
        """Missing values of the free region given everything else: Gaussian with precision
        P_MM + Agg' W Agg and linear term g_M - P_MO z_O + Agg' W y_q, drawn by a banded
        Cholesky factorisation."""
        if len(self.miss_idx) == 0:
            return
        ab, g, u = self._band_system(A, B, d2)
        p, n = self.p, self.n
        zf = self.Z[p:].reshape(-1).copy()
        M = self.miss_idx
        zt = zf.copy(); zt[M] = 0.0
        lin = g[M] - self._band_matvec(ab, u, zt)[M]
        us, parts, ar, ac, aw = self._sub_index(u)
        sub = np.zeros((us + 1, len(M)))
        for dd, j, src_r, src_c in parts:
            sub[us - dd, j] = ab[src_r, src_c]
        if len(ar):
            np.add.at(sub, (us + ar - ac, ac), aw)
            lin = lin + self.Agg.T @ (self.wq * self.yq)
        U = sl.cholesky_banded(sub, lower=False)
        mean = sl.cho_solve_banded((U, False), lin)
        zf[M] = mean + sl.solve_banded((0, us), U, self.rng.standard_normal(len(M)))
        self.Z[p:] = zf.reshape(-1, n)

    def _draw_latent_sparse(self, A, B, d2):
        """Reference implementation of _draw_latent with scipy.sparse (slow; used in tests)."""
        if len(self.miss_idx) == 0:
            return
        T, n, p = self.T, self.n, self.p
        Tf = T - p
        Al = [A[:, l * n:(l + 1) * n] for l in range(p)]
        c = A[:, -1]
        H = sp.eye(Tf * n, format="csr")
        for l in range(p):
            if l + 1 < Tf:
                H = H - sp.kron(sp.eye(Tf, k=-(l + 1)), sp.csr_matrix(Al[l]), format="csr")
        kappa = np.tile(c, Tf)
        Zi = self.Z[:p]
        for t in range(min(p, Tf)):
            for l in range(t + 1, p + 1):                 # lag l of free period t is initial period p + t - l
                kappa[t * n:(t + 1) * n] += Al[l - 1] @ Zi[p + t - l]
        blocks = [B.T @ (B / d2[t][:, None]) for t in range(Tf)]
        Sinv = sp.block_diag(blocks, format="csr")
        P = (H.T @ Sinv @ H).tocsr()
        g = H.T @ (Sinv @ kappa)
        M, O = self.miss_idx, self.obs_idx
        zf = self.Z[p:].reshape(-1)
        Q = P[M][:, M]
        lin = g[M] - (P[M][:, O] @ zf[O] if len(O) else 0.0)
        if self.Agg.shape[0]:
            W = sp.diags(self.wq)
            Q = Q + self.Agg.T @ W @ self.Agg
            lin = lin + self.Agg.T @ (self.wq * self.yq)
        Q = sp.triu(Q).tocoo()
        u = int((Q.col - Q.row).max())
        N = len(M)
        ab = np.zeros((u + 1, N))
        ab[u + Q.row - Q.col, Q.col] = Q.data
        U = sl.cholesky_banded(ab, lower=False)
        mean = sl.cho_solve_banded((U, False), lin)
        draw = mean + sl.solve_banded((0, u), U, self.rng.standard_normal(N))
        zf[M] = draw
        self.Z[p:] = zf.reshape(Tf, n)

    def _draw_A(self, A, B, d2, hyp):
        Y, X = lagmat(self.Z, self.p)
        n = self.n
        W = 1 / d2                                        # Tf x n
        XWX = [(X * W[:, j:j + 1]).T @ X for j in range(n)]
        E = Y - X @ A.T
        for i in range(n):
            Et = E @ B.T                                  # structural residuals
            P0, lin = self._prior_row(i, *hyp)
            P = P0.copy()
            for j in range(i, n):
                b = B[j, i]
                if b == 0.0:
                    continue
                r = Et[:, j] + b * (X @ A[i])
                P += b * b * XWX[j]
                lin = lin + b * (X.T @ (W[:, j] * r))
            cf = sl.cholesky(P, lower=False)
            mean = sl.cho_solve((cf, False), lin)
            A[i] = mean + sl.solve_triangular(cf, self.rng.standard_normal(self.k))
            E[:, i] = Y[:, i] - X @ A[i]
        return A, E

    def _draw_B(self, E, d2):
        n = self.n
        B = np.eye(n)
        for j in range(1, n):
            Xr = -E[:, :j]
            w = 1 / d2[:, j]
            P = np.eye(j) / self.pr.b_var + (Xr * w[:, None]).T @ Xr
            lin = (Xr * w[:, None]).T @ E[:, j]
            cf = sl.cholesky(P, lower=False)
            B[j, :j] = sl.cho_solve((cf, False), lin) + sl.solve_triangular(cf, self.rng.standard_normal(j))
        return B

    def _draw_o(self, Et, h, pj):
        # P(o | e, h) for o in {1} U OGRID
        grid = np.concatenate([[1.0], OGRID])
        lp = np.concatenate([np.log(1 - pj)[None, :], np.repeat((np.log(pj) - np.log(len(OGRID)))[None, :],
                                                                 len(OGRID), 0)])   # G x n
        v = np.exp(h)[None] * grid[:, None, None] ** 2                               # G x Tf x n
        ll = -0.5 * np.log(v) - 0.5 * Et[None] ** 2 / v + lp[:, None, :]
        ll -= ll.max(0, keepdims=True)
        pr = np.exp(ll); pr /= pr.sum(0, keepdims=True)
        u = self.rng.random(Et.shape)
        idx = (pr.cumsum(0) < u[None]).sum(0)
        return grid[np.minimum(idx, len(grid) - 1)]

    def _draw_h(self, Et, o, h, phi, h00):
        Tf, n = Et.shape
        ys = np.log(Et ** 2 + LOGE2_OFFSET) - 2 * np.log(o)
        # mixture indicators
        ll = (np.log(KSC_Q)[:, None, None] - 0.5 * np.log(KSC_V)[:, None, None]
              - 0.5 * (ys[None] - h[None] - KSC_M[:, None, None]) ** 2 / KSC_V[:, None, None])
        ll -= ll.max(0, keepdims=True)
        pr = np.exp(ll); pr /= pr.sum(0, keepdims=True)
        u = self.rng.random(ys.shape)
        s = np.minimum((pr.cumsum(0) < u[None]).sum(0), len(KSC_Q) - 1)
        mm, vv = KSC_M[s], KSC_V[s]
        hn = np.empty_like(h)
        for j in range(n):
            om = np.full(Tf, 1 / phi[j]); om[0] = 1 / self.pr.h0_var
            # precision of D h ~ N(delta0, diag(1/om)): tridiagonal D' Om D + diag(1/vv)
            diag = om.copy(); diag[:-1] += om[1:]
            diag += 1 / vv[:, j]
            off = -om[1:]
            lin = np.zeros(Tf); lin[0] = om[0] * h00[j]
            lin += (ys[:, j] - mm[:, j]) / vv[:, j]
            ab = np.zeros((2, Tf)); ab[0, 1:] = off; ab[1] = diag
            U = sl.cholesky_banded(ab, lower=False)
            mean = sl.cho_solve_banded((U, False), lin)
            hn[:, j] = mean + sl.solve_banded((0, 1), U, self.rng.standard_normal(Tf))
        return hn

    def _draw_phi(self, h):
        dh = np.diff(h, axis=0)
        # prior IG(a0, b0) with a0 = df / 2 and mean b0 / (a0 - 1) = phi_mean (settings_r6.toml)
        a0 = self.pr.phi_df / 2
        b0 = self.pr.phi_mean * (a0 - 1)
        a = a0 + dh.shape[0] / 2
        b = b0 + (dh ** 2).sum(0) / 2
        return b / self.rng.gamma(a, 1.0, size=self.n)

    # ------------------------------------------------------------------ run
    def run(self, draws: int, burn: int, thin: int, horizon: int, keep_from: int = 0) -> Result:
        """Gibbs sampler; after burn-in every thin-th sweep forecasts `horizon` periods
        after the last period of Y. paths hold, per kept draw, z for periods
        T - keep_from .. T + horizon - 1 (in-sample latent draws for the first keep_from)."""
        n, p, T = self.n, self.p, self.T
        Tf = T - p
        rng = self.rng
        A = np.zeros((n, self.k)); A[:, :n] = np.eye(n)
        A[:, -1] = 0.0
        B = np.eye(n)
        h00 = np.log(self.s ** 2)
        h = np.tile(h00, (Tf, 1))
        o = np.ones((Tf, n))
        phi = np.full(n, self.pr.phi_mean)
        pj = np.full(n, self.pr.p_ab[0] / sum(self.pr.p_ab))
        v = np.log([self.pr.lam[0], self.pr.mu[0], self.pr.delta[0]])
        step = np.full(3, 0.3)
        acc = np.zeros(3); tries = np.zeros(3)
        acc_k = np.zeros(3)
        lam_tr, paths = [], []
        A_sum = np.zeros_like(A); out_sum = np.zeros((Tf, n))
        for it in range(draws + burn):
            d2 = (o ** 2) * np.exp(h)
            self._draw_latent(A, B, d2)
            A, E = self._draw_A(A, B, d2, tuple(np.exp(v)))
            B = self._draw_B(E, d2)
            Et = E @ B.T
            o = self._draw_o(Et, h, pj)
            h = self._draw_h(Et, o, h, phi, h00)
            phi = self._draw_phi(h)
            nout = (o > 1).sum(0)
            pj = rng.beta(self.pr.p_ab[0] + nout, self.pr.p_ab[1] + Tf - nout)
            # hyperparameters, one coordinate at a time
            cur = self._log_prior_A(A, *np.exp(v)) + self._log_hyper(v)
            for c in range(3):
                prop = v.copy(); prop[c] += step[c] * rng.standard_normal()
                new = self._log_prior_A(A, *np.exp(prop)) + self._log_hyper(prop)
                tries[c] += 1
                if math.log(rng.random()) < new - cur:
                    v, cur = prop, new
                    acc[c] += 1
                    if it >= burn:
                        acc_k[c] += 1
            if it < burn and (it + 1) % 50 == 0:          # adapt the step during burn-in only
                rate = acc / np.maximum(tries, 1)
                step *= np.exp(np.clip(rate - 0.35, -0.5, 0.5))
                acc[:] = 0; tries[:] = 0
            if it >= burn and (it - burn) % thin == 0:
                lam_tr.append(float(np.exp(v[0])))
                A_sum += A; out_sum += (o > 1)
                paths.append(self._forecast(A, B, h[-1], phi, pj, horizon, keep_from))
        kept = len(paths)
        info = {"lambda_median": float(np.median(lam_tr)), "lambda_ess": ess(np.array(lam_tr)),
                "accept_rate_post_burn": (acc_k / max(draws, 1)).round(3).tolist(), "kept": kept,
                "phi_last": phi.round(5).tolist(), "p_last": pj.round(4).tolist(),
                "A_mean": A_sum / max(kept, 1), "outlier_prob": out_sum / max(kept, 1)}
        return Result(paths=np.array(paths), info=info)

    def _forecast(self, A, B, hT, phi, pj, horizon, keep_from):
        rng, n, p = self.rng, self.n, self.p
        Binv = sl.solve_triangular(B, np.eye(n), lower=True, unit_diagonal=True)
        hist = list(self.Z[-p:])
        h = hT.copy()
        out = [z.copy() for z in self.Z[self.T - keep_from:]] if keep_from else []
        for _ in range(horizon):
            h = h + np.sqrt(phi) * rng.standard_normal(n)
            o = np.where(rng.random(n) < pj, rng.choice(OGRID, size=n), 1.0)
            u = Binv @ (o * np.exp(h / 2) * rng.standard_normal(n))
            x = np.concatenate([np.concatenate(hist[::-1][:p]), [1.0]])
            z = A @ x + u
            hist.append(z)
            out.append(z)
        return np.array(out)


def ess(x: np.ndarray) -> float:
    """Effective sample size from the initial positive sequence of autocorrelations."""
    x = np.asarray(x, float)
    N = len(x)
    if N < 4 or np.var(x) == 0:
        return float(N)
    x = x - x.mean()
    f = np.fft.rfft(x, 2 * N)
    ac = np.fft.irfft(f * np.conj(f))[:N] / (np.arange(N, 0, -1) * x.var())
    s = 0.0
    for t in range(1, N - 1, 2):
        pair = ac[t] + ac[t + 1]
        if pair < 0:
            break
        s += pair
    return float(N / (1 + 2 * s))
