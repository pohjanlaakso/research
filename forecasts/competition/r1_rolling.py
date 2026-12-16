#!/usr/bin/env python3
"""Competition round 1, rolling window: backtest, scores, real-time combination.

    python forecasts/competition/r1_rolling.py

No arguments, offline: reads data/raw/ through datalayer.load, writes
forecasts/competition/rolling.csv, forecasts/competition/rolling_final.csv and results
`comp.r1.rolling.*`. See forecasting/competition/report.py.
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
    report("rolling", produced_by="forecasts/competition/r1_rolling.py")
