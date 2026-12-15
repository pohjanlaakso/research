#!/usr/bin/env python3
"""Round four (variable screen): backtest the challengers of blocks 1..<block> in order and
apply the sequential acceptance rule of forecasting/competition/settings_r4.toml.

    python forecasts/competition/r4_run.py <block>

Offline. Writes forecasts/competition/r4/R4-<id>_<window>.csv (+ .meta.toml, .hyper.json)
for every challenger whose file is missing, and forecasts/competition/r4/decisions.json.
"""
import json
import os
import sys
from pathlib import Path

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ[_k] = _v

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from forecasting.competition.round4 import OUT, decide_block  # noqa: E402

if __name__ == "__main__":
    log = decide_block(int(sys.argv[1]), run=True, verbose=True)
    (OUT / "decisions.json").write_text(json.dumps(log, indent=1))
