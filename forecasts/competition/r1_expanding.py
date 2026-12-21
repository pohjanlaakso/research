#!/usr/bin/env python3
"""Competition round 1, expanding window: backtest, scores, real-time combination, live forecast.

    python forecasts/competition/r1_expanding.py

No arguments, offline: reads data/raw/ through datalayer.load, writes
forecasts/competition/expanding.csv, forecasts/competition/expanding_final.csv and results
`comp.r1.expanding.*`. See forecasting/competition/report.py.
"""
import os
import sys
from pathlib import Path

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ[_k] = _v

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from forecasting.competition.report import report  # noqa: E402

if __name__ == "__main__":
    report("expanding", produced_by="forecasts/competition/r1_expanding.py")
