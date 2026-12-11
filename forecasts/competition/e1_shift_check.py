"""Diagnostic (prints only, records nothing): E1 fitted on the export-volume log level at
origin 2018Q4 and on the same series plus 0.7, under the pinned OpenBLAS kernel the
backtest uses. Location equivariance says both fits should reach the same likelihood and
forecasts that differ by exactly 0.7. Run: python forecasts/competition/e1_shift_check.py"""
import os
os.environ.setdefault("OPENBLAS_CORETYPE", "Haswell")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import copy  # noqa: E402
import sys  # noqa: E402
import warnings  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from forecasting.competition import models as M  # noqa: E402
from forecasting.competition.data import at_origin, full_data  # noqa: E402

warnings.simplefilter("ignore")
a = at_origin(full_data(), pd.Period("2018Q4", freq="Q"))
tgt = "FI_EXP_VOL_SA"
b = copy.deepcopy(a)
b.q[M.TARGETS[tgt]] = b.q[M.TARGETS[tgt]] + 0.7
pa, ra = M.e1(a, tgt, return_fit=True)
pb, rb = M.e1(b, tgt, return_fit=True)
print("log-likelihood, original:", round(ra.llf, 4))
print("log-likelihood, shifted: ", round(rb.llf, 4))
print("largest forecast gap after removing the shift:", round(float(np.max(np.abs(pb - pa - 0.7))), 5))
