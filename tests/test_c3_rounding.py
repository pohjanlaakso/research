"""C3 input rounding (Tatu, 2026-12-16): last-digit differences must not change C3."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from forecasting.competition import models as M  # noqa: E402


def _case(seed: int = 7):
    rng = np.random.default_rng(seed)
    org = np.repeat(np.arange(60), M.H)
    step = np.tile(np.arange(1, M.H + 1), 60)
    # inputs on the C3_DECIMALS grid, so a tiny perturbation cannot cross a rounding boundary
    X = np.round(np.column_stack([step, rng.normal(size=(len(step), 7))]), M.C3_DECIMALS)
    err = np.round(0.1 * (step > 6) + rng.normal(0, 0.01, len(step)), M.C3_DECIMALS)
    now = np.round(np.column_stack([np.arange(1, M.H + 1), rng.normal(size=(M.H, 7))]), M.C3_DECIMALS)
    return X, err, now, org


def test_c3_ignores_last_digit_noise():
    X, err, now, org = _case()
    base = M.c3_correction(X, err, now, org)
    rng = np.random.default_rng(11)
    jit = lambda a: a + rng.uniform(-1e-12, 1e-12, a.shape)  # noqa: E731
    again = M.c3_correction(jit(X), jit(err), jit(now), org)
    assert np.array_equal(base, again)


def test_c3_rounding_moves_output_only_slightly():
    X, err, now, org = _case()
    base = M.c3_correction(X, err, now, org)
    rng = np.random.default_rng(13)
    # perturbations below half a rounding unit are removed before the trees
    half = 0.4 * 10.0 ** -M.C3_DECIMALS
    shifted = M.c3_correction(X + rng.uniform(-half, half, X.shape),
                              err + rng.uniform(-half, half, err.shape), now, org)
    assert np.array_equal(base, shifted)
