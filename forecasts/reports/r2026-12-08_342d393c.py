#!/usr/bin/env python3
"""Figures and chart for forecast round 2026-12-08_342d393c (origin 2026Q3).

    python forecasts/reports/r2026-12-08_342d393c.py

No arguments, offline: reads forecasts/log.csv and the round's input vintages in
data/raw/, writes results/results.json entries `fc.2026-12-08_342d393c.*` and
notes/figures/2026-12-08-first-trade-forecast.png. See forecasting/report.py.
"""
import os
import sys
from pathlib import Path

# Same numbers on every machine: the MLE optimisers are sensitive to the last bits of
# BLAS results, which depend on the CPU kernel OpenBLAS picks and on threading. Pin
# both before numpy is imported (CI runners differ in CPU from the session).
for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ[_k] = _v

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from forecasting.report import report  # noqa: E402

RUN_ID = "2026-12-08_342d393c"

if __name__ == "__main__":
    out = report(RUN_ID, produced_by=f"forecasts/reports/r{RUN_ID}.py",
                 chart=ROOT / "notes" / "figures" / "2026-12-08-first-trade-forecast.png")
    print(f"{len(out)} results recorded for round {RUN_ID}")
