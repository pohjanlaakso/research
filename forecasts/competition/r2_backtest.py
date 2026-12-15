#!/usr/bin/env python3
"""Competition round two, locally run competitors (A2, A3, F1, F2, F3): backtest both windows.

    python forecasts/competition/r2_backtest.py [expanding|rolling]

Offline: reads data/raw/ through datalayer.load; writes forecasts/competition/r2_<window>.csv
and its .meta.toml (check sums, library versions). Origins run in four processes.
"""
import os
import sys
from pathlib import Path

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ[_k] = _v

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from forecasting.competition.round2 import run  # noqa: E402

if __name__ == "__main__":
    import warnings
    warnings.simplefilter("ignore")
    for w in (sys.argv[1:] or ["expanding", "rolling"]):
        run(w, verbose=True)
