"""Univariate forecasting models and the equal-weight ensemble.

All models are fitted to log levels and return, per target period, the point forecast
(the exponentiated log forecast, i.e. a median) and 80% / 95% intervals in levels.

Benchmarks (always run, docs/forecasting.md part 3):
  naive   random walk, ARIMA(0,1,0)
  drift   random walk with drift, ARIMA(0,1,0) + drift
Models:
  ar      ARIMA(p,1,0) + drift, p in 1..4 by AIC
  arima   ARIMA(1,1,1) + drift
  ets     ETS(A,Ad,N) on logs: additive error, damped additive trend
Ensemble (Tatu, 2026-12-08: equal weights first):
  ensemble  equal-weight mean of the members' points; intervals by averaging the
            members' quantiles. Other weightings are tested as registered hypotheses.
Seasonal naive is not a benchmark here because the first targets are published SA
series; add it for non-adjusted targets.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

BENCHMARKS = ("naive", "drift")
MEMBERS = ("ar", "arima", "ets")
ENSEMBLE = "ensemble"
ALL = BENCHMARKS + MEMBERS + (ENSEMBLE,)
COLS = ["point", "lo80", "hi80", "lo95", "hi95"]


def _arima(y: np.ndarray, order: tuple[int, int, int], trend: str, h: int):
    from statsmodels.tsa.arima.model import ARIMA

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = ARIMA(y, order=order, trend=trend).fit()
    return res


def _frame(res, h: int) -> np.ndarray:
    fc = res.get_forecast(h)
    mean = np.asarray(fc.predicted_mean)
    c80 = np.asarray(fc.conf_int(alpha=0.2))
    c95 = np.asarray(fc.conf_int(alpha=0.05))
    return np.column_stack([mean, c80[:, 0], c80[:, 1], c95[:, 0], c95[:, 1]])


def _naive(y, h):
    return _frame(_arima(y, (0, 1, 0), "n", h), h)


def _drift(y, h):
    return _frame(_arima(y, (0, 1, 0), "t", h), h)


def _ar(y, h):
    best = min((_arima(y, (p, 1, 0), "t", h) for p in range(1, 5)), key=lambda r: r.aic)
    return _frame(best, h)


def _arima111(y, h):
    return _frame(_arima(y, (1, 1, 1), "t", h), h)


def _ets(y, h):
    from statsmodels.tsa.exponential_smoothing.ets import ETSModel

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = ETSModel(pd.Series(y), error="add", trend="add", damped_trend=True).fit(disp=False)
        pred = res.get_prediction(start=len(y), end=len(y) + h - 1)
        f80 = pred.summary_frame(alpha=0.2)
        f95 = pred.summary_frame(alpha=0.05)
    return np.column_stack([f80["mean"], f80["pi_lower"], f80["pi_upper"],
                            f95["pi_lower"], f95["pi_upper"]]).astype(float)


FITTERS = {"naive": _naive, "drift": _drift, "ar": _ar, "arima": _arima111, "ets": _ets}


def forecast(y: pd.Series, periods: pd.PeriodIndex,
             models: tuple[str, ...] = ALL) -> dict[str, pd.DataFrame]:
    """Forecasts for `periods` (consecutive, starting right after y's last period) from
    every model in `models`, as {model: DataFrame[point, lo80, hi80, lo95, hi95]} in
    levels. `y` must be positive (it is modelled in logs)."""
    y = y.dropna()
    if periods[0] != y.index[-1] + 1:
        raise ValueError(f"first target {periods[0]} must follow the last observation "
                         f"{y.index[-1]}")
    if (y <= 0).any():
        raise ValueError("series must be positive (models are fitted to logs)")
    logy = np.log(y.to_numpy(dtype=float))
    h = len(periods)
    np.random.seed(0)  # in case a statsmodels routine simulates
    out = {}
    for m in models:
        if m == ENSEMBLE:
            continue
        arr = np.exp(FITTERS[m](logy, h))
        out[m] = pd.DataFrame(arr, index=periods, columns=COLS)
    if ENSEMBLE in models:
        missing = [m for m in MEMBERS if m not in out]
        out.update({m: forecast(y, periods, (m,))[m] for m in missing})
        out[ENSEMBLE] = ensemble({m: out[m] for m in MEMBERS})
    return out


def ensemble(members: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Equal-weight mean of points; interval bounds by averaging members' quantiles."""
    frames = list(members.values())
    return sum(frames) / len(frames)


def mase_scale(y: pd.Series) -> float:
    """In-sample one-step naive MAE (levels): the MASE denominator at this origin."""
    d = y.dropna().diff().abs().dropna()
    return float(d.mean())
