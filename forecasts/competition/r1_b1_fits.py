#!/usr/bin/env python3
"""Fit B1's hyperparameters at every round-one origin and store them.

    python forecasts/competition/r1_b1_fits.py

No arguments, offline. Writes forecasts/competition/r1_b1_fits.json, which r1_expanding.py
and r1_rolling.py read, so that their figures agree within
the recompute tolerance on every processor (see forecasts/competition/r1_b1_fits.md). Rerun it when B1, its data or the libraries change; on
a processor without AVX-512 the round-one figures then move and must be recorded again.
"""
import os
import sys
from pathlib import Path

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ[_k] = _v

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from forecasting.competition.backtest import write_b1_fits  # noqa: E402

if __name__ == "__main__":
    write_b1_fits()
