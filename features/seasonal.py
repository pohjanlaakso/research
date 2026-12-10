"""Seasonal adjustment.

Tatu's decision (2026-12-08) asked for parity with Statistics Finland's TRAMO/SEATS.
Which method Statistics Finland uses is not sourced in this repo: the earlier stat.fi
web-page quotes were removed (Statistics Finland facts come only from the stat.fi API,
Tatu 2026-12-10). We use the closest method that runs in CI without Java:
X-13ARIMA-SEATS run with its SEATS
decomposition (`method="seats"`). It shares SEATS' ARIMA-model-based signal extraction;
the pre-adjustment (outliers, calendar) uses X-13's regARIMA instead of TRAMO, so
results are close to, not identical with, JDemetra+ TRAMO/SEATS. STL (statsmodels) is
used only when the X-13 binary is missing or fails, and the result says so.

Every own adjustment is two-sided (adding data revises the past), so it is model
output and may not feed a forecast as an input computed on the full sample.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import warnings
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

BINARIES = ("x13as", "x13as_ascii", "x13as_html")
SEATS_TABLES = {"s10": "seasonal", "s11": "sa", "s12": "trend", "s13": "irregular"}
X11_TABLES = {"d10": "seasonal", "d11": "sa", "d12": "trend", "d13": "irregular"}


class X13Error(RuntimeError):
    pass


@dataclass
class SAResult:
    sa: pd.Series
    trend: pd.Series
    seasonal: pd.Series
    irregular: pd.Series
    method: str                       # "x13-seats" | "x13-x11" | "stl"
    notes: list[str] = field(default_factory=list)
    label: str = "MODEL"              # own adjustment is always model output


def x13_binary() -> str | None:
    """Path of the X-13ARIMA-SEATS binary: $X13PATH, else the first of BINARIES on PATH."""
    env = os.environ.get("X13PATH")
    if env and Path(env).is_file():
        return env
    for b in BINARIES:
        p = shutil.which(b)
        if p:
            return p
    return None


def _period_index(s: pd.Series) -> pd.PeriodIndex:
    idx = s.index
    if isinstance(idx, pd.PeriodIndex):
        return idx
    return pd.PeriodIndex([str(x) for x in idx], freq=_freq_of(idx))


def _freq_of(idx) -> str:
    first = str(idx[0])
    return "Q" if "Q" in first else "M"


def spec(s: pd.Series, method: str = "seats", title: str = "series") -> str:
    """The X-13 .spc text for series `s` (PeriodIndex, quarterly or monthly)."""
    idx = _period_index(s)
    period = 4 if idx.freqstr.startswith("Q") else 12
    sub = idx[0].quarter if period == 4 else idx[0].month
    data = "\n".join(f"  {v:.10g}" for v in s.to_numpy(dtype=float))
    tables = SEATS_TABLES if method == "seats" else X11_TABLES
    save = " ".join(tables)
    decomp = f"seats{{ save=({save}) }}" if method == "seats" else f"x11{{ save=({save}) }}"
    return (f'series{{ title="{title[:60]}" start={idx[0].year}.{sub} period={period}\n'
            f" data=(\n{data}\n ) }}\n"
            "transform{ function=auto }\n"
            "regression{ aictest=(td easter) }\n"
            "automdl{ }\n"
            "outlier{ }\n"
            f"{decomp}\n")


def read_table(text: str, freq: str) -> pd.Series:
    """Parse an X-13 saved table (header, a dashed line, then `yyyypp value` rows)."""
    rows, started = [], False
    for line in text.splitlines():
        if not started:
            started = line.startswith("---")
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        d, v = parts[0], float(parts[1])
        y, p = int(d[:4]), int(d[4:])
        rows.append((pd.Period(year=y, quarter=p, freq="Q") if freq == "Q"
                     else pd.Period(year=y, month=p, freq="M"), v))
    if not rows:
        raise X13Error("saved table has no rows")
    idx, vals = zip(*rows)
    return pd.Series(vals, index=pd.PeriodIndex(idx))


def x13(s: pd.Series, method: str = "seats", binary: str | None = None,
        timeout: int = 120) -> SAResult:
    """Adjust `s` with X-13ARIMA-SEATS (method "seats" or "x11")."""
    if method not in ("seats", "x11"):
        raise ValueError("method must be 'seats' or 'x11'")
    binary = binary or x13_binary()
    if not binary:
        raise X13Error("X-13ARIMA-SEATS binary not found (install the x13as package or "
                       "set X13PATH)")
    s = s.dropna()
    idx = _period_index(s)
    freq = "Q" if idx.freqstr.startswith("Q") else "M"
    tables = SEATS_TABLES if method == "seats" else X11_TABLES
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "series.spc").write_text(spec(s.set_axis(idx), method), encoding="ascii")
        r = subprocess.run([binary, "series"], cwd=d, capture_output=True, text=True,
                           timeout=timeout)
        out = {}
        for ext, name in tables.items():
            f = Path(d) / f"series.{ext}"
            if f.exists():
                out[name] = read_table(f.read_text(encoding="latin-1"), freq)
        if "sa" not in out:
            err = Path(d) / "series.err"
            msg = err.read_text(encoding="latin-1")[-2000:] if err.exists() else r.stdout[-2000:]
            raise X13Error(f"X-13 wrote no adjusted series (exit {r.returncode}): {msg}")
    sa = out["sa"].reindex(idx)
    nan = pd.Series(np.nan, index=idx)
    return SAResult(sa=sa, trend=out.get("trend", nan).reindex(idx),
                    seasonal=out.get("seasonal", nan).reindex(idx),
                    irregular=out.get("irregular", nan).reindex(idx),
                    method=f"x13-{method}")


def stl(s: pd.Series, robust: bool = True) -> SAResult:
    """STL decomposition (on logs when the series is positive, so factors are
    multiplicative like X-13's usual log transform)."""
    from statsmodels.tsa.seasonal import STL

    s = s.dropna()
    idx = _period_index(s)
    period = 4 if idx.freqstr.startswith("Q") else 12
    y = s.to_numpy(dtype=float)
    logged = bool((y > 0).all())
    res = STL(np.log(y) if logged else y, period=period, robust=robust).fit()
    f = np.exp if logged else (lambda a: a)
    sa = f(res.trend + res.resid)
    seasonal = f(res.seasonal) if logged else res.seasonal
    return SAResult(sa=pd.Series(sa, index=idx), trend=pd.Series(f(res.trend), index=idx),
                    seasonal=pd.Series(seasonal, index=idx),
                    irregular=pd.Series(f(res.resid) if logged else res.resid, index=idx),
                    method="stl", notes=["log" if logged else "levels"])


def seasonal_adjust(s: pd.Series, method: str = "seats", fallback: bool = True) -> SAResult:
    """Own seasonal adjustment: X-13 (SEATS by default); STL if X-13 is unavailable or
    fails and `fallback` is true. The returned `method` names what actually ran."""
    if method == "stl":
        return stl(s)
    try:
        return x13(s, method=method)
    except (X13Error, subprocess.TimeoutExpired, OSError) as e:
        if not fallback:
            raise
        warnings.warn(f"X-13 failed, using STL fallback: {e}", stacklevel=2)
        r = stl(s)
        r.notes.append(f"fallback from x13-{method}: {str(e)[:200]}")
        return r
