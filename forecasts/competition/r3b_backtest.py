#!/usr/bin/env python3
"""Competition round three step b: backtest the registered variants of the new incumbent B1-CPB on the
price targets, both windows (forecasting/competition/round3.py, settings_r3.toml).

    python forecasts/competition/r3b_backtest.py [expanding|rolling]

Offline. Writes forecasts/competition/r3b_<window>.csv, .meta.toml (check sums, optimiser
failures, library versions) and .hyper.json (hyperparameters per origin and model).
"""
import os
import sys
from pathlib import Path

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ[_k] = _v

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from forecasting.competition.round3 import run  # noqa: E402

if __name__ == "__main__":
    for w in (sys.argv[1:] or ["expanding", "rolling"]):
        run(w, verbose=True, step="r3b")
