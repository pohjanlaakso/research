#!/usr/bin/env python3
"""Competition round three step b (expanding window): B1 variants and the price targets, scored from the
committed backtest CSV (forecasts/competition/r3b_expanding.csv, written by r3b_backtest.py).

    python forecasts/competition/r3b_expanding.py

Offline. Writes results comp.r3b.expanding.* (MASE, ratios to the incumbent B1-CPB and to B1,
provisional Holm-adjusted tests).
"""
import os
import sys
from pathlib import Path

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ[_k] = _v

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from forecasting.competition.round3 import report_r3b  # noqa: E402

if __name__ == "__main__":
    report_r3b("expanding", produced_by="forecasts/competition/r3b_expanding.py")
