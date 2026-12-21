"""Kalman filter, likelihood and disturbance smoother for

    s(t) = T s(t-1) + R e(t),   e ~ N(0, Q)
    y(t) = Z s(t) + u(t),       u ~ N(0, H),   missing entries of y are NaN.

The smoother follows Durbin and Koopman (Time Series Analysis by State Space Methods,
2nd ed., sections 4.4-4.5) with the timing above: e(t) is the shock that moves s(t-1)
to s(t). The initial state has mean zero and covariance `P0` (large for the unit-root
states: an approximate diffuse start); the first `burn` periods are left out of the
likelihood.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Filtered:
    loglik: float
    a_pred: list          # a(t|t-1)
    P_pred: list          # P(t|t-1)
    v: list               # innovations (observed entries only)
    Finv: list
    K: list               # T P Z' F^-1 for the next prediction
    idx: list             # observed entries per period


def kfilter(T, R, Q, Z, H, Y, P0, burn: int = 0) -> Filtered:
    n = T.shape[0]
    RQR = R @ Q @ R.T
    a = np.zeros(n)
    P = T @ P0 @ T.T + RQR
    ll = 0.0
    out = Filtered(0.0, [], [], [], [], [], [])
    for t in range(Y.shape[0]):
        out.a_pred.append(a.copy())
        out.P_pred.append(P.copy())
        ix = np.flatnonzero(~np.isnan(Y[t]))
        out.idx.append(ix)
        if ix.size == 0:
            out.v.append(None); out.Finv.append(None); out.K.append(None)
            a = T @ a
            P = T @ P @ T.T + RQR
            continue
        Zt = Z[ix]
        v = Y[t, ix] - Zt @ a
        F = Zt @ P @ Zt.T + H[np.ix_(ix, ix)]
        F = (F + F.T) / 2
        try:
            cF = np.linalg.cholesky(F)
        except np.linalg.LinAlgError:
            return Filtered(-np.inf, [], [], [], [], [], [])
        Finv = np.linalg.inv(F)
        if t >= burn:
            ll += -0.5 * (ix.size * np.log(2 * np.pi) + 2 * np.log(np.diag(cF)).sum() + v @ Finv @ v)
        PZ = P @ Zt.T
        a_upd = a + PZ @ Finv @ v
        P_upd = P - PZ @ Finv @ PZ.T
        out.v.append(v); out.Finv.append(Finv); out.K.append(PZ @ Finv)
        a = T @ a_upd
        P = T @ P_upd @ T.T + RQR
        P = (P + P.T) / 2
    out.loglik = ll
    out.a_next = a      # a(T+1|T)
    out.P_next = P
    return out


def smooth(T, R, Q, Z, H, Y, P0) -> tuple[np.ndarray, np.ndarray]:
    """Smoothed states s(t|n) and smoothed shocks e(t|n), t = 0..n-1 (e(0) is the shock
    into the first period from the zero initial state)."""
    f = kfilter(T, R, Q, Z, H, Y, P0)
    if not np.isfinite(f.loglik):
        raise ValueError("filter failed")
    nT, n = Y.shape[0], T.shape[0]
    r = np.zeros(n)            # r(t) for the current t, going backwards
    states = np.zeros((nT, n))
    shocks = np.zeros((nT, R.shape[1]))
    QRt = Q @ R.T
    for t in range(nT - 1, -1, -1):
        ix = f.idx[t]
        # r_{t-1|filtered-at-t}: information at and after t about s(t)
        if ix.size:
            Zt = Z[ix]
            L = np.eye(n) - f.K[t] @ Zt          # in terms of the updated state
            r_t = Zt.T @ f.Finv[t] @ f.v[t] + L.T @ r
        else:
            r_t = r
        states[t] = f.a_pred[t] + f.P_pred[t] @ r_t
        # s(t) = T s(t-1) + R e(t): E[e(t)|all] = Q R' r_t
        shocks[t] = QRt @ r_t
        r = T.T @ r_t
    return states, shocks
