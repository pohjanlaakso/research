#!/usr/bin/env python3
"""Competition round two, expanding window: scores, round-two combination and provisional tests
from the committed backtest CSVs (round one, r2_expanding.csv, c1/, c2/).

    python forecasts/competition/r2_expanding.py

Offline. Writes results comp.r2.expanding.* and forecasts/competition/r2_expanding_final.csv. The
backtests are written by forecasts/competition/r2_backtest.py (A2, A3, F1-F3) and the
c1-backtest and c2-backtest workflows; each CSV is checked against its meta check sums.
"""
import os
import sys
from pathlib import Path

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ[_k] = _v

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from forecasting.competition.report_r2 import report_r2  # noqa: E402

if __name__ == "__main__":
    report_r2("expanding", produced_by="forecasts/competition/r2_expanding.py")
