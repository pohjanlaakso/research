"""Fingerprint of the model code, settings and data vintages behind a saved posterior."""
from __future__ import annotations

import hashlib
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CODE = ["dsge/linear.py", "dsge/kalman.py", "dsge/model.py", "dsge/estimate.py", "dsge/data.py",
        "dsge/estimate_2026Q3.py",   # sampler settings and pilot logic
        # the data layer the DSGE reads through
        "forecasting/competition/data.py", "forecasting/competition/round3.py",
        "forecasting/competition/models.py"]
SERIES = ["FI_QNA_EXP_Q", "FI_QNA_IMP_Q", "FI_QNA_DEMAND_Q", "WORLD_CPB_WTM_M",
          "EA_EUROSTAT_EURUSD_M", "RATES_EUROSTAT_3M_Q", "FI_EUROSTAT_NAQ_GDP_Q",
          "FI_EUROSTAT_NAQ_EMP_Q", "FI_NAIO_USE_BP_IMP_A", "FI_NAIO_USE_BP_TOTAL_A",
          "BIS_EER_WEIGHTS_BROAD"]


def code_hash() -> str:
    h = hashlib.sha256()
    for f in CODE:
        h.update((ROOT / f).read_bytes())
    return h.hexdigest()


def fingerprint(origin: str) -> dict:
    reg = tomllib.loads((ROOT / "data" / "series.toml").read_text())["series"]
    return {"origin": origin, "code_sha256": code_hash(),
            "vintages": ";".join(f"{s}={reg[s]['vintage']}" for s in SERIES)}
