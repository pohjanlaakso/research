#!/usr/bin/env python3
"""Round four final checks (settings_r4_b5.toml [final]): the four-lag check and the holdout.

    python forecasts/competition/r4_final.py [--run]

With --run, backtests the four-lag challenger if its files are missing (both windows).
Without it, offline from the committed files: writes results comp.r4.final.*.
"""
import os
import sys
from pathlib import Path

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ[_k] = _v

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from forecasting.competition.round4 import final_checks, report_final  # noqa: E402

if __name__ == "__main__":
    if "--run" in sys.argv:
        final_checks(run=True)
    else:
        report_final(produced_by="forecasts/competition/r4_final.py")
