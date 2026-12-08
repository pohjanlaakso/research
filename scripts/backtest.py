#!/usr/bin/env python3
"""Pseudo out-of-sample (rolling-origin) evaluation of every model on every target.

    python scripts/backtest.py [--first-origin 2012Q4] [--horizon 13]

At each origin from --first-origin to the second-to-last published quarter, fit on data
up to the origin (latest pinned vintage) and forecast --horizon quarters; score against
the same vintage. Writes forecasts/backtest_summary.csv (forecasting/metrics.py columns).
This flatters every model, because revised data were not known at the time; the
real-time record is forecasts/log.csv scored by scripts/score_forecasts.py. Both are
model output ([MODEL]).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from features import build, load_specs  # noqa: E402
from forecasting.metrics import summarise  # noqa: E402
from forecasting.models import ALL, forecast, mase_scale  # noqa: E402
from forecasting.targets import load_targets  # noqa: E402

OUT = ROOT / "forecasts" / "backtest_summary.csv"


def run(first_origin: str, horizon: int) -> pd.DataFrame:
    targets, _ = load_targets()
    specs = load_specs()
    rows = []
    for name, t in targets.items():
        y = build(t["feature"], specs).dropna()
        origins = [p for p in y.index if pd.Period(first_origin, freq="Q") <= p < y.index[-1]]
        for o in origins:
            train = y.loc[:o]
            periods = pd.period_range(o + 1, periods=horizon, freq="Q")
            fc = forecast(train, periods, ALL)
            scale, last = mase_scale(train), float(train.iloc[-1])
            for m, f in fc.items():
                for p, r in f.iterrows():
                    rows.append({"target": name, "model": m, "origin_period": str(o),
                                 "horizon": (p - o).n, **r.to_dict(), "scale": scale,
                                 "last": last, "actual": y.get(p, float("nan"))})
    return pd.DataFrame(rows)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--first-origin", default="2012Q4")
    ap.add_argument("--horizon", type=int, default=13)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    detail = run(args.first_origin, args.horizon)
    summary = summarise(detail)
    summary.insert(0, "evaluation", "pseudo-oos-latest-vintage")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    summary.to_csv(args.out, index=False, float_format="%.6g")
    print(f"backtest: {detail['origin_period'].nunique()} origins, {len(summary)} rows -> "
          f"{args.out.relative_to(ROOT) if args.out.is_relative_to(ROOT) else args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
