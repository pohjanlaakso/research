#!/usr/bin/env python3
"""Estimate the Finland DSGE at forecast origin 2026Q3 and save the posterior.

    python findsge/estimate_2026Q3.py       (about 25 minutes on four cores)

Four Metropolis chains from dispersed starting points. Writes
findsge/output/posterior_2026Q3.npz and .meta.toml; the draws are committed because a
Markov chain depends on floating-point details of the machine.
"""
import os
import sys
from pathlib import Path

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ[_k] = _v

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from concurrent.futures import ProcessPoolExecutor  # noqa: E402

import numpy as np  # noqa: E402

from findsge import estimate as E  # noqa: E402
from findsge import model as Mo  # noqa: E402
from findsge.data import dataset  # noqa: E402
from findsge.meta import fingerprint, write_meta  # noqa: E402

ORIGIN, SEED, CHAINS = "2026Q3", 20261222, 4
DRAWS, BURN, THIN, PILOT = 60000, 10000, 25, 1500
OUT = ROOT / "findsge" / "output" / f"posterior_{ORIGIN}"


def chain(args):
    k, u0, C = args
    post = E.Posterior(dataset(ORIGIN))
    L, rng = np.linalg.cholesky(C), np.random.default_rng(SEED + 100 + k)
    # dispersed start: twice the approximate posterior spread around the mode
    while True:
        u = u0 + 2 * L @ rng.standard_normal(len(u0))
        if np.isfinite(post.logpost_u(u)):
            break
    scale = 2.38 / np.sqrt(len(u0))
    for r in range(12):                       # tune the step on discarded draws
        kept, acc = E.rwmh(post, u, L * scale, PILOT, SEED + 1000 * k + r)
        u = kept[-1]
        if 0.18 <= acc <= 0.35:
            break
        scale *= np.exp(np.clip(2 * (acc - 0.25), -0.7, 0.7))
    else:
        raise RuntimeError("pilot runs did not reach 18-35% acceptance")
    kept, acc = E.rwmh(post, u, L * scale, DRAWS, SEED + k, thin=THIN)
    print(f"chain {k}: scale {scale:.3f} acceptance {acc:.3f}", flush=True)
    return kept[BURN // THIN:], acc


def main() -> None:
    post = E.Posterior(dataset(ORIGIN))
    th, lp = E.mode(post)
    print(f"mode {lp:.3f}", flush=True)
    w, V = np.linalg.eigh(E.hessian_u(post, th))
    print(f"smallest Hessian eigenvalue {w.min():.3g}", flush=True)
    C = V @ np.diag(1 / np.maximum(w, 0.05)) @ V.T
    with ProcessPoolExecutor(CHAINS) as ex:
        res = list(ex.map(chain, [(k, E.to_u(th), C) for k in range(CHAINS)]))
    U = np.array([r[0] for r in res])
    rhat = E.split_rhat(U)
    print("largest split R-hat", rhat.max().round(3), Mo.NAMES[int(rhat.argmax())], flush=True)
    np.savez_compressed(OUT.with_suffix(".npz"), mode=th, logpost_mode=lp, draws=E.from_u(U), rhat=rhat,
                        acceptance=np.array([r[1] for r in res]), names=np.array(Mo.NAMES))
    write_meta(OUT.with_suffix(".meta.toml"),
               fingerprint(ORIGIN) | {"seed": SEED, "chains": CHAINS, "draws": DRAWS, "burn": BURN,
                                      "thin": THIN, "logpost_mode": float(lp), "max_rhat": float(rhat.max())})


if __name__ == "__main__":
    main()
