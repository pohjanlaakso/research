"""Fingerprint of the model code and data vintages behind saved estimates, so a report
refuses draws or backtests made with other code or data."""
from __future__ import annotations

import hashlib
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CODE = ["findsge/model.py", "findsge/data.py", "findsge/estimate.py", "dsge/linear.py", "dsge/data.py",
        "dsge/model.py", "dsge/estimate.py", "forecasting/competition/data.py",
        "forecasting/competition/round3.py"]
# what else decides each saved file: the sampler's script, or the forecast code
POSTERIOR_CODE = ["findsge/estimate_2026Q3.py"]
BACKTEST_CODE = ["findsge/backtest.py", "findsge/analysis.py", "dsge/kalman.py"]
SERIES = ["FI_QNA_EXP_Q", "FI_QNA_IMP_Q", "FI_QNA_DEMAND_Q", "WORLD_CPB_WTM_M", "EA_EUROSTAT_EURUSD_M",
          "RATES_EUROSTAT_3M_Q", "FI_EUROSTAT_NAQ_GDP_Q", "FI_EUROSTAT_NAQ_EMP_Q",
          "FI_NAIO_IOT_IXI_TOTAL_A", "FI_NAIO_IOT_IXI_IMP_A", "FI_BIS_EER_M", "BIS_EER_WEIGHTS_BROAD"]


def fingerprint(origin: str) -> dict:
    h = hashlib.sha256()
    for f in CODE + (BACKTEST_CODE if origin == "backtest" else POSTERIOR_CODE):
        h.update((ROOT / f).read_bytes())
    reg = tomllib.loads((ROOT / "data" / "series.toml").read_text())["series"]
    return {"origin": origin, "code_sha256": h.hexdigest(),
            "vintages": ";".join(f"{s}={reg[s]['vintage']}" for s in SERIES)}


def write_meta(path: Path, meta: dict) -> None:
    path.write_text("".join(f'{k} = "{v}"\n' if isinstance(v, str) else f"{k} = {v!r}\n"
                            for k, v in meta.items()))


def check(path: Path, origin: str) -> dict:
    meta, now = tomllib.loads(path.read_text()), fingerprint(origin)
    for k in ("code_sha256", "vintages"):
        if meta[k] != now[k]:
            raise SystemExit(f"{path.name} is stale ({k} changed): run its script again")
    return meta
