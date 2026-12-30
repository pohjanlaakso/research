"""Shared helpers of the DSGE scripts: numerical environment, settings, folders, files."""
from __future__ import annotations

import os

# Single-threaded linear algebra, set before numpy is imported: the chains run in parallel
# processes, and repeated runs on one computer give identical numbers.
for _name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_name] = "1"
os.environ["OPENBLAS_CORETYPE"] = "Haswell"

import hashlib  # noqa: E402
import json  # noqa: E402
import sys  # noqa: E402
import tomllib  # noqa: E402
from pathlib import Path  # noqa: E402

import pandas as pd  # noqa: E402

from findsge.dataset import Dataset, make_dataset  # noqa: E402

HERE = Path(__file__).resolve().parent
RUNS = Path(os.environ.get("QUARTERLY_DSGE_RUNS", HERE / "runs"))    # runs/<origin>/<date>_<time>/
SETTINGS = tomllib.loads((HERE / "settings.toml").read_text(encoding="utf-8"))


def quarter(text: str) -> pd.Period:
    return pd.Period(text, freq="Q")


def forecast_quarters(origin: pd.Period) -> pd.PeriodIndex:
    last = pd.Period(f"{(origin + 1).year + SETTINGS['timing']['years_ahead']}Q4", freq="Q")
    return pd.period_range(origin + 1, last, freq="Q")


def pick_run(origin: str | None, run: str | None) -> Path:
    """The run to work on: the newest origin and its newest run, unless named."""
    pattern = f"{quarter(origin) if origin else '*Q*'}/{run or '*'}/data/calibration.json"
    done = sorted(p.parents[1] for p in RUNS.glob(pattern))
    if not done:
        sys.exit(f"No prepared data found ({RUNS / pattern}). Run step 1 first:  python step1_data.py")
    return done[-1]


def write_levels(levels: pd.DataFrame, path: Path) -> None:
    out = levels.copy()
    out.index = out.index.astype(str)
    out.to_csv(path, float_format="%.17g", index_label="period")


def read_dataset(folder: Path) -> Dataset:
    levels = pd.read_csv(folder / "data" / "levels.csv", index_col="period").astype(float)
    levels.index = pd.PeriodIndex(levels.index, freq="Q")
    calib = read_json(folder / "data" / "calibration.json")
    return make_dataset(levels, calib, levels.index[-1])


def write_json(obj, path: Path) -> None:
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def fingerprint(folder: Path) -> str:
    """sha256 of the run's data and the model code: step 3 refuses an estimate made with others."""
    h = hashlib.sha256()
    for f in [folder / "data" / "levels.csv", folder / "data" / "calibration.json",
              *(HERE / "findsge" / f"{m}.py" for m in ("dataset", "model", "estimate")), HERE / "dsge" / "linear.py"]:
        h.update(f.read_bytes())
    return h.hexdigest()
