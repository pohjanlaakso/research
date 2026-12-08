"""Declarative features: features/specs.toml -> pandas Series.

    [feature.<NAME>]
    input = "<series ID in data/series.toml>"
    select = { <dimension> = "<code>", ... }   # one column of the panel
    sa = "published" | "own" | "none"          # published = source's SA variant ([OBS])
    pipeline = ["log", "diff"]                 # steps applied in order

Steps are one-sided (a value depends only on the past) unless listed in TWO_SIDED.
A feature with any two-sided step is flagged `two_sided` and `forecast_input()` refuses
it: forecasts compute such features inside each origin instead (no look-ahead).
"""
from __future__ import annotations

import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

from .seasonal import seasonal_adjust

ROOT = Path(__file__).resolve().parent.parent
SPECS = Path(__file__).resolve().parent / "specs.toml"


def _period(s: pd.Series) -> int:
    return 4 if str(s.index[0]).find("Q") >= 0 else 12


ONE_SIDED = {
    "log": lambda s: np.log(s),
    "diff": lambda s: s.diff(),
    "sdiff": lambda s: s.diff(_period(s)),
    "yoy": lambda s: 100 * (s / s.shift(_period(s)) - 1),
}
TWO_SIDED = {
    "sa": lambda s: seasonal_adjust(s).sa,
    "sa_stl": lambda s: seasonal_adjust(s, method="stl").sa,
}


def apply(s: pd.Series, steps: list[str]) -> pd.Series:
    for st in steps:
        fn = ONE_SIDED.get(st) or TWO_SIDED.get(st)
        if fn is None:
            raise ValueError(f"unknown step {st!r}; known: {sorted(ONE_SIDED | TWO_SIDED)}")
        s = fn(s)
    return s


def is_two_sided(spec: dict) -> bool:
    return spec.get("sa") == "own" or any(st in TWO_SIDED for st in spec.get("pipeline", []))


def load_specs(path: Path = SPECS) -> dict[str, dict]:
    return tomllib.loads(path.read_text(encoding="utf-8")).get("feature", {})


def select(df: pd.DataFrame, sel: dict) -> pd.Series:
    """One column of a loaded panel as a Series indexed by period."""
    m = pd.Series(True, index=df.index)
    for k, v in sel.items():
        m &= df[k].astype(str) == str(v)
    sub = df[m]
    if sub.empty:
        raise KeyError(f"selection {sel} matches no rows of {df.attrs.get('series_id')}")
    if sub["period"].duplicated().any():
        raise KeyError(f"selection {sel} is not unique per period; add dimensions")
    s = sub.set_index("period")["value"].astype(float)
    s.index = pd.PeriodIndex(s.index.astype(str), freq="Q" if "Q" in str(s.index[0]) else "M")
    s.attrs = dict(df.attrs, select=sel)
    return s


def build(name: str, specs: dict | None = None, frame: pd.DataFrame | None = None) -> pd.Series:
    """Compute feature `name` from its pinned input (or from `frame`, for tests)."""
    specs = specs or load_specs()
    sp = specs[name]
    if frame is None:
        from datalayer import load
        frame = load(sp["input"])
    s = select(frame, sp.get("select", {}))
    if sp.get("sa") == "own":
        s = seasonal_adjust(s).sa
    out = apply(s, sp.get("pipeline", []))
    out.attrs = dict(s.attrs, feature=name, two_sided=is_two_sided(sp),
                     label="MODEL" if is_two_sided(sp) else "OBS")
    return out


def forecast_input(name: str, specs: dict | None = None) -> pd.Series:
    """Like build(), but refuses two-sided features (they would leak the future)."""
    specs = specs or load_specs()
    if is_two_sided(specs[name]):
        raise ValueError(f"{name} is two-sided; compute it inside each forecast origin")
    return build(name, specs)


def unit_root_report(s: pd.Series, regression: str = "c") -> dict:
    """ADF (H0: unit root) and KPSS (H0: stationary) side by side, as model output."""
    from statsmodels.tsa.stattools import adfuller, kpss
    import warnings

    y = s.dropna().to_numpy(dtype=float)
    adf = adfuller(y, regression=regression, autolag="AIC")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # KPSS warns when p is outside its lookup table
        kp = kpss(y, regression=regression, nlags="auto")
    adf_rej, kpss_rej = adf[1] < 0.05, kp[1] < 0.05
    verdict = ("stationary" if adf_rej and not kpss_rej else
               "unit root" if kpss_rej and not adf_rej else "inconclusive")
    return {"adf_stat": adf[0], "adf_p": adf[1], "kpss_stat": kp[0], "kpss_p": kp[1],
            "verdict": verdict, "n": len(y)}
