"""The quarterly forecast scripts (quarterly/) reproduce the recorded model-competition
forecasts at origin 2026Q3 from the pinned data: B1-CPB-L2 (forecasts/competition/
r3b_expanding.csv) and A2 (r2_expanding.csv; prices there are value minus volume)."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "2026Q3"
NAMES = {"FI_EXP_VOL_SA": "export volume", "FI_IMP_VOL_SA": "import volume",
         "FI_EXP_PRICE_SA": "export price", "FI_IMP_PRICE_SA": "import price"}


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    out = tmp_path_factory.mktemp("quarterly_runs")
    env = {**os.environ, "QUARTERLY_RUNS": str(out)}
    for args in (["step1_data.py", "--pinned", "--origin", ORIGIN], ["step2_bvar.py"], ["step3_dfm.py"]):
        subprocess.run([sys.executable, str(ROOT / "quarterly" / args[0]), *args[1:]], env=env,
                       check=True, capture_output=True, text=True)
    return out / ORIGIN / "forecasts"


def _recorded(file: str, model: str) -> pd.DataFrame:
    r = pd.read_csv(ROOT / "forecasts" / "competition" / file)
    return r[(r["origin"] == ORIGIN) & (r["model"] == model) & (r["window"] == "expanding")]


def test_bvar_matches_b1_cpb_l2(run):
    mine = pd.read_csv(run / "BVAR.csv")
    ref = _recorded("r3b_expanding.csv", "B1-CPB-L2")
    assert len(ref) == 4 * 13
    for target, name in NAMES.items():
        r = ref[ref["target"] == target].sort_values("step")
        m = mine[mine["variable"] == name].sort_values("step")
        scale = 100.0 if "price" in name else 1.0
        np.testing.assert_allclose(m["log_median"], r["log_forecast"], rtol=0, atol=1e-12)
        np.testing.assert_allclose(m["p10"], np.exp(r["q10"]) * scale, rtol=1e-8)
        np.testing.assert_allclose(m["p90"], np.exp(r["q90"]) * scale, rtol=1e-8)


def test_dfm_matches_a2(run):
    mine = pd.read_csv(run / "DFM.csv")
    ref = _recorded("r2_expanding.csv", "A2")
    path = {t: ref[ref["target"] == t].sort_values("step")["log_forecast"].to_numpy()
            for t in ("FI_EXP_VOL_SA", "FI_EXP_VAL_SA", "FI_IMP_VOL_SA", "FI_IMP_VAL_SA")}
    want = {"export volume": path["FI_EXP_VOL_SA"], "import volume": path["FI_IMP_VOL_SA"],
            "export price": path["FI_EXP_VAL_SA"] - path["FI_EXP_VOL_SA"],
            "import price": path["FI_IMP_VAL_SA"] - path["FI_IMP_VOL_SA"]}
    for name, w in want.items():
        m = mine[mine["variable"] == name].sort_values("step")
        assert len(m) == 13
        np.testing.assert_allclose(m["log_median"], w, rtol=0, atol=1e-12)
