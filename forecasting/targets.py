"""Forecast targets and horizons (forecasting/targets.toml)."""
from __future__ import annotations

import tomllib
from pathlib import Path

import pandas as pd

TARGETS = Path(__file__).resolve().parent / "targets.toml"


def load_targets(path: Path = TARGETS) -> tuple[dict[str, dict], dict]:
    cfg = tomllib.loads(path.read_text(encoding="utf-8"))
    return cfg.get("target", {}), cfg.get("horizon", {})


def target_periods(origin: pd.Period, horizon: dict) -> pd.PeriodIndex:
    """Quarters after `origin` up to the configured end ("year+N" or a fixed "YYYYQq")."""
    first = origin + 1
    end = horizon.get("end", "year+3")
    if end.startswith("year+"):
        last = pd.Period(year=first.year + int(end[5:]), quarter=4, freq="Q")
    else:
        last = pd.Period(end, freq="Q")
    if last < first:
        raise ValueError(f"horizon end {last} is before the first target {first}")
    return pd.period_range(first, last, freq="Q")
