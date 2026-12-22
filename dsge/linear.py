"""Linear rational-expectations models: a small builder and Sims' gensys solver.

A model is written equation by equation in the form

    sum_j a_j * v_j(t) + sum_j b_j * v_j(t-1) + sum_j c_j * E_t v_j(t+1) + sum_k d_k * e_k(t) = 0

Each forward term E_t v(t+1) gets an expectation variable `E:v` (value at t) and the
identity v(t) = E:v(t-1) + eta(t). The system is then

    G0 y(t) = G1 y(t-1) + Psi e(t) + Pi eta(t)

and gensys (Sims 2002, "Solving linear rational expectations models", Computational
Economics 20) returns y(t) = T y(t-1) + R e(t). Generalised eigenvalues up to `div` in
modulus are treated as stable, so unit roots (random walks) are allowed.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.linalg import ordqz, svd


class NoSolution(Exception):
    pass


@dataclass
class Builder:
    vars: list[str] = field(default_factory=list)
    shocks: list[str] = field(default_factory=list)
    eqs: list[tuple[str, dict, dict, dict, dict]] = field(default_factory=list)

    def var(self, *names: str) -> None:
        for n in names:
            if n in self.vars:
                raise ValueError(f"duplicate variable {n}")
            self.vars.append(n)

    def shock(self, *names: str) -> None:
        self.shocks.extend(names)

    def eq(self, name: str, now: dict, lag: dict | None = None, lead: dict | None = None,
           shocks: dict | None = None) -> None:
        """One equation, everything on one side (= 0)."""
        self.eqs.append((name, dict(now), dict(lag or {}), dict(lead or {}), dict(shocks or {})))

    def build(self) -> "System":
        fwd = sorted({v for _, _, _, lead, _ in self.eqs for v in lead})
        names = list(self.vars) + [f"E:{v}" for v in fwd]
        ix = {v: i for i, v in enumerate(names)}
        for _, now, lag, lead, sh in self.eqs:
            for v in (*now, *lag, *lead):
                if v not in ix:
                    raise KeyError(f"unknown variable {v}")
            for s in sh:
                if s not in self.shocks:
                    raise KeyError(f"unknown shock {s}")
        n = len(names)
        if len(self.eqs) + len(fwd) != n:
            raise ValueError(f"{len(self.eqs)} equations + {len(fwd)} expectation identities "
                             f"for {n} variables")
        G0 = np.zeros((n, n))
        G1 = np.zeros((n, n))
        Psi = np.zeros((n, len(self.shocks)))
        Pi = np.zeros((n, len(fwd)))
        sx = {s: i for i, s in enumerate(self.shocks)}
        for r, (_, now, lag, lead, sh) in enumerate(self.eqs):
            for v, a in now.items():
                G0[r, ix[v]] += a
            for v, b in lag.items():
                G1[r, ix[v]] -= b
            for v, c in lead.items():
                G0[r, ix[f"E:{v}"]] += c
            for s, d in sh.items():
                Psi[r, sx[s]] -= d
        for k, v in enumerate(fwd):
            r = len(self.eqs) + k
            G0[r, ix[v]] = 1.0
            G1[r, ix[f"E:{v}"]] = 1.0
            Pi[r, k] = 1.0
        return System(names=names, shocks=list(self.shocks), G0=G0, G1=G1, Psi=Psi, Pi=Pi,
                      eq_names=[e[0] for e in self.eqs] + [f"E:{v}" for v in fwd])


@dataclass
class System:
    names: list[str]
    shocks: list[str]
    G0: np.ndarray
    G1: np.ndarray
    Psi: np.ndarray
    Pi: np.ndarray
    eq_names: list[str]

    def solve(self, div: float = 1.0 + 1e-6) -> tuple[np.ndarray, np.ndarray]:
        return gensys(self.G0, self.G1, self.Psi, self.Pi, div)


def gensys(G0, G1, Psi, Pi, div: float = 1.0 + 1e-6, tol: float = 1e-8):
    """Sims' gensys without constant. Returns (T, R) with y(t) = T y(t-1) + R e(t).
    Raises NoSolution when no solution exists or it is not unique."""
    n = G0.shape[0]
    AA, BB, alpha, beta, Q, Z = ordqz(
        G0.astype(complex), G1.astype(complex), output="complex",
        sort=lambda a, b: np.abs(b) <= div * np.abs(a))
    if np.any((np.abs(alpha) < tol) & (np.abs(beta) < tol)):
        raise NoSolution("coincident zeros (singular pencil)")
    q = Q.conj().T                       # Sims' convention: q G0 z = a
    ns = int(np.sum(np.abs(beta) <= div * np.abs(alpha)))
    nu = n - ns
    q1, q2 = q[:ns], q[ns:]
    etawt = q2 @ Pi
    if nu:
        u, d, vh = svd(etawt, full_matrices=False)
        keep = d > tol * max(1.0, d.max(initial=0.0))
        ueta, deta, veta = u[:, keep], d[keep], vh[keep].conj().T
        if np.linalg.norm((np.eye(nu) - ueta @ ueta.conj().T) @ (q2 @ Psi)) > 1e-6:
            raise NoSolution("no stable solution (existence fails)")
    else:
        ueta = np.zeros((0, 0)); deta = np.zeros(0); veta = np.zeros((Pi.shape[1], 0))
    etawt1 = q1 @ Pi
    u1, d1, vh1 = svd(etawt1, full_matrices=False)
    keep1 = d1 > tol * max(1.0, d1.max(initial=0.0))
    ueta1, deta1, veta1 = u1[:, keep1], d1[keep1], vh1[keep1].conj().T
    if veta1.size and np.linalg.norm(veta1 - veta @ (veta.conj().T @ veta1)) > 1e-6:
        raise NoSolution("indeterminacy (solution not unique)")
    if nu and veta1.size:
        X = ueta @ np.diag(1 / deta) @ veta.conj().T @ veta1 @ np.diag(deta1) @ ueta1.conj().T
    else:
        X = np.zeros((nu, ns), dtype=complex)
    tmat = np.hstack([np.eye(ns), -X.conj().T])
    a, b = AA, BB
    Gt0 = np.vstack([tmat @ a, np.hstack([np.zeros((nu, ns)), np.eye(nu)])])
    Gt1 = np.vstack([tmat @ b, np.zeros((nu, n))])
    G0I = np.linalg.inv(Gt0)
    Tm = G0I @ Gt1
    imp = G0I @ np.vstack([tmat @ q @ Psi, np.zeros((nu, Psi.shape[1]))])
    Tm = Z @ Tm @ Z.conj().T
    imp = Z @ imp
    if np.max(np.abs(Tm.imag)) > 1e-6 or np.max(np.abs(imp.imag), initial=0) > 1e-6:
        raise NoSolution("complex solution")
    return Tm.real, imp.real
