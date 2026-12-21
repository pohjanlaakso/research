"""Diagnostic (records no result; its printed output is saved next to it as
e1_shift_check.txt): E1 fitted on each target's log level at
origin 2018Q4 that tests/test_competition_maths.py checks, and on the same series plus 0.7, under the pinned OpenBLAS kernel the
backtest uses. Location equivariance says both fits should reach the same likelihood and
forecasts that differ by exactly 0.7. Run: python forecasts/competition/e1_shift_check.py > forecasts/competition/e1_shift_check.txt"""
import os
os.environ["OPENBLAS_CORETYPE"] = "Haswell"     # forced, as in the recording scripts
for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_v] = "1"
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
print("e1 code fingerprint:", M.e1_code_fingerprint())
a = at_origin(full_data(), pd.Period("2018Q4", freq="Q"))
for tgt in ("FI_EXP_VOL_SA", "FI_IMP_VAL_SA"):      # the targets the equivariance test uses
    col = M.TARGETS[tgt]
    b = copy.deepcopy(a)
    b.q[col] = b.q[col] + 0.7
    pa, ra = M.e1(a, tgt, return_fit=True)
    pb, rb = M.e1(b, tgt, return_fit=True)
    gap = float(np.max(np.abs(pb - pa - 0.7)))
    limit = 0.05 * float(a.q[col].loc[:a.T].diff().std())          # the test's threshold
    print(tgt)
    print("  log-likelihood original / shifted:", round(ra.llf, 4), "/", round(rb.llf, 4))
    print("  optimiser converged original / shifted:", ra.mle_retvals.get("converged"),
          "/", rb.mle_retvals.get("converged"))
    print("  largest forecast gap after removing the shift:", round(gap, 5),
          "| test limit:", round(limit, 5), "|", "FAILS" if gap >= limit else "passes")
