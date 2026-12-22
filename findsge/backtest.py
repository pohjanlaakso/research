#!/usr/bin/env python3
"""Pseudo out-of-sample backtest of the Finland DSGE on the competition's origins.

    python findsge/backtest.py [origin ...]        (all origins: about an hour, 4 processes)

At every origin from 2012Q4 the model is re-estimated (posterior mode, expanding window
from 2000Q1) on data published by then, and forecasts export and import volumes and
prices 1 to 13 quarters ahead. Writes findsge/output/backtest.csv in the layout of the
BVAR's backtest (forecasts/competition/r3b_expanding.csv) and the modes per origin.
Origins are independent of each other: each estimation starts from the prior mean.
"""
import os
import sys
from pathlib import Path

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ[_k] = _v

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from concurrent.futures import ProcessPoolExecutor  # noqa: E402

import pandas as pd  # noqa: E402

from findsge import analysis as A  # noqa: E402
from findsge import estimate as E  # noqa: E402
from findsge import model as Mo  # noqa: E402
from findsge.data import dataset  # noqa: E402
from findsge.meta import fingerprint, write_meta  # noqa: E402

H, OUT = 13, ROOT / "findsge" / "output"
ORIGINS = pd.period_range("2012Q4", "2026Q2", freq="Q")


def one(T: str):
    post = E.Posterior(dataset(T))
    th, lp = E.mode(post)
    f = A.forecast(post.ss(th), post, H, list(A.TARGETS.values()))
    name = {v: k for k, v in A.TARGETS.items()}
    T_ = pd.Period(T, freq="Q")
    rows = [(T, "expanding", name[r.var], "DSGE", r.step, str(T_ + r.step), r.log_forecast, r.q10, r.q90)
            for r in f.itertuples()]
    return T, lp, th, rows


def main(origins) -> None:
    fc, modes = [], []
    with ProcessPoolExecutor(4) as ex:
        for T, lp, th, rows in ex.map(one, origins):
            fc += rows
            modes.append({"origin": T, "logpost": lp, **dict(zip(Mo.NAMES, th))})
            print(T, round(lp, 2), flush=True)
    pd.DataFrame(fc, columns=["origin", "window", "target", "model", "step", "period", "log_forecast",
                              "q10", "q90"]).to_csv(OUT / "backtest.csv", index=False, float_format="%.10g")
    pd.DataFrame(modes).to_csv(OUT / "backtest_modes.csv", index=False, float_format="%.8g")
    write_meta(OUT / "backtest.meta.toml", fingerprint("backtest") | {"n_origins": len(modes)})


if __name__ == "__main__":
    main(sys.argv[1:] or [str(T) for T in ORIGINS])
