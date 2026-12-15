#!/usr/bin/env python3
"""Round four, block three (variable screen): records the decisions, ratios and registered
tests from the committed backtest files (forecasts/competition/r4/, written by r4_run.py).

    python forecasts/competition/r4_block3.py

Offline. Writes results comp.r4.<test id>.*.
"""
import os
import sys
from pathlib import Path

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ[_k] = _v

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from forecasting.competition.round4 import report_block  # noqa: E402

if __name__ == "__main__":
    report_block(3, produced_by="forecasts/competition/r4_block3.py")
