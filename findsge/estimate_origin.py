#!/usr/bin/env python3
"""Estimate the Finland DSGE at a forecast origin and save the posterior.

    python findsge/estimate_origin.py [--origin 2026Q3]      (over an hour on four cores)

Four Metropolis chains from dispersed starting points. Writes
findsge/output/posterior_<origin>.npz and .meta.toml; the draws are committed because a
Markov chain depends on floating-point details of the machine.
"""
import argparse
import os
import sys
from pathlib import Path

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ[_k] = _v

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from findsge import estimate as E  # noqa: E402
from findsge import model as Mo  # noqa: E402
from findsge.data import dataset  # noqa: E402
from findsge.meta import ORIGIN, fingerprint, write_meta  # noqa: E402

SAMPLER = E.Sampler(seed=20261222)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--origin", default=ORIGIN, help=f"default: {ORIGIN}, the origin the note reports")
    origin = ap.parse_args().origin
    out = ROOT / "findsge" / "output" / f"posterior_{origin}"
    ds = dataset(origin)
    th, lp = E.best_mode(E.Posterior(ds))
    print(f"mode {lp:.3f}", flush=True)
    r = E.sample(ds, th, SAMPLER)
    print(f"largest split R-hat {r['rhat'].max():.3f} {Mo.NAMES[int(r['rhat'].argmax())]}, "
          f"fewest effective draws {r['ess'].min():.0f} {Mo.NAMES[int(r['ess'].argmin())]}", flush=True)
    np.savez_compressed(out.with_suffix(".npz"), mode=th, logpost_mode=lp, names=np.array(Mo.NAMES), **r)
    sp = SAMPLER
    write_meta(out.with_suffix(".meta.toml"),
               fingerprint(origin) | {"seed": sp.seed, "chains": sp.chains, "draws": sp.draws, "burn": sp.burn,
                                      "thin": sp.thin, "logpost_mode": float(lp),
                                      "max_rhat": float(r["rhat"].max()), "min_ess": float(r["ess"].min())})


if __name__ == "__main__":
    main()
