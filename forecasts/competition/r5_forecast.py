#!/usr/bin/env python3
"""Round five: log one prospective forecast round of B1-CPB-L2 and R5-ADDON
(forecasting/competition/settings_r5.toml) to forecasts/competition/r5/log.csv.

    python forecasts/competition/r5_forecast.py [--force] [--dry-run]

Offline; uses the pinned vintages only. The origin is the last published quarter of the
QNA targets. A round is skipped when the input vintages equal the last logged round's,
unless --force. input_vintages lists every pinned series the run read (recorded from
datalayer.load calls). All values are model output ([MODEL]).
"""
import argparse
import datetime as dt
import os
import subprocess
import sys
from pathlib import Path

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ[_k] = _v

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import warnings  # noqa: E402

import pandas as pd  # noqa: E402

import datalayer  # noqa: E402
from forecasting import log as flog  # noqa: E402

READ: set[str] = set()
_load = datalayer.load


def _recording_load(series_id, *a, **k):
    READ.add(series_id)
    return _load(series_id, *a, **k)


datalayer.load = _recording_load        # before the modules that call datalayer.load run

from forecasting.competition import round5 as R5  # noqa: E402
from forecasting.competition.data import full_data  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    warnings.simplefilter("ignore")
    now = dt.datetime.now(dt.timezone.utc)
    full = full_data()
    T = full.q["x_vol"].dropna().index.max()
    rows, conv = R5.make_rows(full, pd.Period(T, freq="Q"), "", "", "", "")
    if READ - set(R5.SERIES):
        raise SystemExit(f"the run read series not registered in round5.SERIES: {sorted(READ - set(R5.SERIES))}")
    vint = ";".join(sorted(f"{s}@{datalayer.get(s).vintage}" for s in READ))
    old = R5.read_log()
    if old and not args.force and old[-1]["input_vintages"] == vint:
        print(f"skip: input vintages unchanged since run {old[-1]['run_id']}")
        return 0
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                         text=True).stdout.strip() or "unknown"
    rid = R5.run_id_of(now.strftime("%Y-%m-%d"), vint)
    if any(r["run_id"] == rid for r in old):
        print(f"skip: run {rid} is already logged")
        return 0
    for r in rows:
        r.update(run_id=rid, created_utc=now.strftime("%Y-%m-%dT%H:%M:%SZ"), commit=sha,
                 input_vintages=vint)
    if args.dry_run:
        print(f"dry run: {len(rows)} rows, origin {T}, run {rid}")
        return 0
    flog.append(rows, R5.LOG)
    R5.record_run(rid, str(T), conv)
    if not all(conv.values()):
        print(f"WARNING: hyperparameter search did not converge: {[m for m, ok in conv.items() if not ok]}")
    print(f"appended {len(rows)} rows, origin {T}, run {rid} -> {R5.LOG.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
