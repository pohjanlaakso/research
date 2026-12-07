"""Named transforms. The name is what goes in results.json's `transform` field."""
from __future__ import annotations

import pandas as pd

LAGS = {"A": 1, "Q": 4, "M": 12}


def _value_at(df: pd.DataFrame, period: str) -> float:
    hit = df.loc[df["period"].astype(str) == str(period), "value"]
    if hit.empty:
        raise KeyError(f"period {period!r} not in data (have {df['period'].min()}..{df['period'].max()})")
    if len(hit) > 1:
        raise ValueError(f"period {period!r} matches {len(hit)} rows; filter dimensions first")
    return float(hit.iloc[0])


def level(df, period, freq):
    return _value_at(df, period)


def yoy_pct(df, period, freq):
    """Percent change on the same period a year earlier."""
    lag = LAGS[freq]
    periods = list(df["period"].astype(str))
    i = periods.index(str(period)) if str(period) in periods else None
    if i is None or i - lag < 0:
        raise KeyError(f"need {period!r} and the period {lag} step(s) before it")
    prev = _value_at(df, periods[i - lag])
    return (_value_at(df, period) / prev - 1.0) * 100.0


def diff(df, period, freq):
    """Change on the previous period, in the series' units."""
    periods = list(df["period"].astype(str))
    i = periods.index(str(period))
    if i == 0:
        raise KeyError(f"no period before {period!r}")
    return _value_at(df, period) - _value_at(df, periods[i - 1])


TRANSFORMS = {"level": level, "yoy_pct": yoy_pct, "diff": diff}
UNITS = {"level": None, "yoy_pct": "percent", "diff": None}


def apply(name: str, df: pd.DataFrame, period: str, freq: str) -> float:
    if name not in TRANSFORMS:
        raise KeyError(f"unknown transform {name!r}; known: {sorted(TRANSFORMS)}")
    return TRANSFORMS[name](df, period, freq)
