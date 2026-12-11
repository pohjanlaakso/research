"""Shared helpers for the math-based tests (docs/testing.md).

Not a test module: pytest collects only test_*.py. Everything here is seeded and
synthetic (made-up numbers), never repository data.
"""
from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd
from scipy import stats

SEED = 20261211


def rng(seed: int = SEED) -> np.random.Generator:
    return np.random.default_rng(seed)


def quarterly(values, start: str = "2000Q1") -> pd.Series:
    values = np.asarray(values, dtype=float)
    return pd.Series(values, index=pd.period_range(start, periods=len(values), freq="Q"))


def random_walk_log(n: int, drift: float = 0.0, sigma: float = 0.02, level: float = 4.0,
                    seed: int = SEED) -> np.ndarray:
    """log y_t = level + sum_{s<=t} (drift + e_s), e_s ~ N(0, sigma^2)."""
    return level + np.cumsum(drift + rng(seed).normal(0.0, sigma, n))


def arma_diffs(n: int, phi: float = 0.0, theta: float = 0.0, mu: float = 0.0,
               sigma: float = 0.02, burn: int = 200, seed: int = SEED) -> np.ndarray:
    """ARMA(1,1) for the differences: (d_t - mu) = phi (d_{t-1} - mu) + e_t + theta e_{t-1}."""
    e = rng(seed).normal(0.0, sigma, n + burn)
    d = np.zeros(n + burn)
    for t in range(1, n + burn):
        d[t] = phi * d[t - 1] + e[t] + theta * e[t - 1]
    return mu + d[burn:]


def binomial_band(p: float, n: int, z: float = 4.0) -> tuple[float, float]:
    """Acceptance band for an observed rejection/coverage rate whose true value is p,
    from n independent Monte Carlo draws: p +/- z * sqrt(p (1 - p) / n). z = 4 keeps a
    seeded test far from flaky while still catching a wrong rate."""
    half = z * np.sqrt(p * (1 - p) / n)
    return p - half, p + half


def normal_quantile_ratio(level_hi: float = 0.95, level_lo: float = 0.80) -> float:
    """z_{(1+hi)/2} / z_{(1+lo)/2}: the ratio of Gaussian interval half-widths."""
    return stats.norm.ppf((1 + level_hi) / 2) / stats.norm.ppf((1 + level_lo) / 2)


def assert_no_lookahead(fn: Callable[[pd.Series], pd.Series | float], y: pd.Series,
                        origin, perturb: float = 1e6, atol: float = 1e-10) -> None:
    """Leakage check (Tatu, 2026-12-11: fit every scaling, normalisation and average
    within the estimation window only).

    `fn` maps a series to a value or series. Its result at `origin` (values for periods
    up to `origin` when it returns a series) must not change when every observation
    after `origin` is replaced by garbage. Raises AssertionError on look-ahead."""
    origin = pd.Period(origin, freq=y.index.freq)
    poisoned = y.copy()
    after = poisoned.index > origin
    if not after.any():
        raise ValueError("origin must leave some observations after it")
    poisoned[after] = poisoned[after] * 0 + perturb + np.arange(after.sum())
    a, b = fn(y), fn(poisoned)
    if isinstance(a, pd.Series):
        a, b = a.loc[:origin], b.loc[:origin]
        pd.testing.assert_series_equal(a, b, check_exact=False, atol=atol, rtol=0)
    else:
        np.testing.assert_allclose(a, b, atol=atol, rtol=0)
