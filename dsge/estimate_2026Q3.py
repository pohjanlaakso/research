#!/usr/bin/env python3
"""Estimate the trade DSGE at forecast origin 2026Q3 and save the posterior.

    python dsge/estimate_2026Q3.py            (about 20-30 minutes on one core)

Writes dsge/output/posterior_2026Q3.npz (mode, Hessian, draws) and a .meta.toml with
the code hash, the data vintages and the settings, so dsge/report_2026Q3.py can check
that the saved draws belong to the current model and data. The Markov chain depends on
floating-point details of the CPU, so the draws are saved and committed rather than
re-drawn by scripts/recompute.py (the same pattern as the committed backtest CSVs).
"""
import os
import sys
from pathlib import Path

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ[_k] = _v

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from dsge import estimate as E  # noqa: E402
from dsge import model as Mo  # noqa: E402
from dsge.data import dataset  # noqa: E402
from dsge.meta import fingerprint  # noqa: E402

ORIGIN = "2026Q3"
SEED = 20261221
PILOT, DRAWS, BURN, THIN = 2000, 200000, 50000, 50
OUT = ROOT / "dsge" / "output" / f"posterior_{ORIGIN}"


def psd_inverse(Hs: np.ndarray) -> np.ndarray:
    w, V = np.linalg.eigh((Hs + Hs.T) / 2)
    w = np.maximum(w, 1e-2)       # curvature floor: proposal s.d. at most 10 in logit units
    return V @ np.diag(1 / w) @ V.T


def main() -> None:
    ds = dataset(ORIGIN)
    post = E.Posterior(ds)
    th, lp, _ = E.mode(post, maxiter=8000)
    th, lp, _ = E.mode(post, start=th, maxiter=4000)      # restart to polish
    print(f"mode log posterior {lp:.3f}", flush=True)
    Hs = E.hessian_u(post, th)
    cov = psd_inverse(Hs)
    scale = 2.38 / np.sqrt(len(th))
    for _ in range(8):                                      # pilot runs: target 20-40% acceptance
        _, acc = E.rwmh(post, th, cov, PILOT, SEED, scale=scale)
        print(f"pilot scale {scale:.3f} acceptance {acc:.3f}", flush=True)
        if 0.2 <= acc <= 0.4:
            break                                           # the chain uses a checked scale
        scale *= np.exp(acc - 0.3) if acc > 0.4 else 0.6
    else:
        raise RuntimeError("pilot runs did not reach 20-40% acceptance")
    chain, acc = E.rwmh(post, th, cov, DRAWS, SEED + 1, scale=scale)
    draws = chain[BURN::THIN]
    print(f"chain acceptance {acc:.3f}, {len(draws)} draws kept", flush=True)
    np.savez_compressed(OUT.with_suffix(".npz"), mode=th, logpost_mode=lp, hessian_u=Hs,
                        draws=draws, acceptance=acc, scale=scale, names=np.array(Mo.NAMES))
    meta = fingerprint(ORIGIN) | {"seed": SEED, "draws": DRAWS, "burn": BURN, "thin": THIN,
                                  "acceptance": float(acc), "scale": float(scale),
                                  "logpost_mode": float(lp)}
    OUT.with_suffix(".meta.toml").write_text(
        "".join(f"{k} = {v!r}\n".replace("'", '"') for k, v in meta.items()))


if __name__ == "__main__":
    main()
