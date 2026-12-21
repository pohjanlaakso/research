#!/usr/bin/env python3
"""H-0055: H2 C3 vs B2: import volume, nowcast horizons. See forecasting/competition/hyptest.py."""
import os
import sys
from pathlib import Path

for _k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[_k] = "1"
os.environ["OPENBLAS_CORETYPE"] = "Haswell"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from forecasting.competition.hyptest import run  # noqa: E402

if __name__ == "__main__":
    run("H-0055", produced_by="analysis/H-0055.py")
