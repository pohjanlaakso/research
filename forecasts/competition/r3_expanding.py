#!/usr/bin/env python3
"""Competition round three (expanding window): B1 variants and the price targets, scored from the
committed backtest CSV (forecasts/competition/r3_expanding.csv, written by r3_backtest.py).

    python forecasts/competition/r3_expanding.py

Offline. Writes results comp.r3.expanding.* (MASE, ratios to B1 and the benchmark, coverage,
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

from forecasting.competition.round3 import report_r3  # noqa: E402

if __name__ == "__main__":
    report_r3("expanding", produced_by="forecasts/competition/r3_expanding.py")
