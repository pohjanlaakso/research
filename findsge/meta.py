"""Fingerprint of the model code and data vintages behind saved estimates, so a report
refuses draws or backtests made with other code or data."""
from __future__ import annotations

import hashlib
import tomllib
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "2026Q3"          # the origin whose results are recorded and in the note
CODE = ["findsge/model.py", "findsge/data.py", "findsge/dataset.py", "findsge/estimate.py", "dsge/linear.py",
        "dsge/data.py", "forecasting/competition/data.py", "forecasting/competition/round3.py",
        "forecasting/competition/settings_r3.toml"]
# what else decides each saved file: the sampler's script, or the forecast code
POSTERIOR_CODE = ["findsge/estimate_origin.py"]
SENSITIVITY_CODE = ["findsge/sensitivity.py", "findsge/analysis.py"]
BACKTEST_CODE = ["findsge/backtest.py", "findsge/analysis.py", "dsge/kalman.py"]
SERIES = ["FI_QNA_EXP_Q", "FI_QNA_IMP_Q", "FI_QNA_DEMAND_Q", "WORLD_CPB_WTM_M", "EA_EUROSTAT_EURUSD_M",
          "RATES_EUROSTAT_3M_Q", "FI_EUROSTAT_NAQ_GDP_Q", "FI_EUROSTAT_NAQ_EMP_Q",
          "FI_NAIO_IOT_IXI_TOTAL_A", "FI_NAIO_USE_BP_TOTAL_A", "FI_NAIO_IOT_IXI_IMP_A", "FI_BIS_EER_M", "BIS_EER_WEIGHTS_BROAD"]

VINTAGES = [*SERIES, "PARTNERS_BIS_EER_M"]        # the last one sizes the euro scenario


def fingerprint(origin: str) -> dict:
    """origin: a quarter for a posterior, or "backtest" or "sensitivity"."""
    h = hashlib.sha256()
    for f in CODE + {"backtest": BACKTEST_CODE, "sensitivity": SENSITIVITY_CODE}.get(origin, POSTERIOR_CODE):
        h.update((ROOT / f).read_bytes())
    reg = tomllib.loads((ROOT / "data" / "series.toml").read_text())["series"]
    return {"origin": origin, "recorded_origin": ORIGIN, "code_sha256": h.hexdigest(),
            "packages": ";".join(f"{p}={version(p)}" for p in ("numpy", "scipy", "pandas")),
            "vintages": ";".join(f"{s}={reg[s]['vintage']}" for s in VINTAGES)}


def write_meta(path: Path, meta: dict) -> None:
    path.write_text("".join(f'{k} = "{v}"\n' if isinstance(v, str) else f"{k} = {v!r}\n"
                            for k, v in meta.items()))


def write_checked(path: Path, before: dict, extra: dict) -> None:
    """Save the fingerprint taken when the run started, or refuse if code or data changed during it."""
    if fingerprint(before["origin"]) != before:
        raise SystemExit("code or data changed during the run: run it again")
    write_meta(path, before | extra)


def check(path: Path, origin: str) -> dict:
    meta, now = tomllib.loads(path.read_text()), fingerprint(origin)
    for k in ("origin", "recorded_origin", "code_sha256", "packages", "vintages"):
        if meta.get(k) != now[k]:
            raise SystemExit(f"{path.name} is stale ({k} changed): run its script again")
    return meta
