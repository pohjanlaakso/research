"""Step 3 of 3: forecast export and import volumes and prices with the mixed-frequency
dynamic factor model.

    python step3_dfm.py                  # the newest origin step 1 prepared
    python step3_dfm.py --origin 2026Q3

The model is A2 of the model competition (the best model on prices). In outline:

  1. Read the monthly indicators and quarterly national accounts that step 1 prepared,
     and turn them into growth rates (100 x log change).
  2. Two unobserved monthly factors drive everything: a "global" factor behind world
     trade and partner-country industrial production, and a "Finland" factor behind
     Customs trade values, Finnish industrial production and trade prices. The
     factors follow a VAR(2); each series also has its own AR(1) noise.
  3. The quarterly series (export and import volumes and values) load on both factors.
     A quarterly growth rate is tied to the monthly factors by the Mariano-Murasawa
     weights, so months already published inform the current quarter.
  4. Estimate by EM with the Kalman filter (statsmodels DynamicFactorMQ), forecast the
     monthly factors forward, and read off quarterly growth in the last month of each
     quarter. Prices are value / volume.

The model gives point forecasts only (no percentiles).

Output: runs/<origin>/<run>/forecasts/DFM.csv, DFM_annual.csv, DFM.png.
"""
from __future__ import annotations

import argparse
import sys
import warnings

import common as C  # sets the numerical environment before numpy is imported

import numpy as np
import pandas as pd

S = C.SETTINGS["dfm"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--origin", help="origin quarter, e.g. 2026Q3 (default: the newest prepared)")
    ap.add_argument("--run", help="run folder of that origin, e.g. 20261228_101500 (default: the newest)")
    a = ap.parse_args()

    folder = C.pick_run(a.origin, a.run)
    missing = C.read_json(folder / "data" / "info.json")["factor_model_series_missing"]
    if missing:
        sys.exit(f"The factor model cannot run on {folder}: step 1 could not download {', '.join(missing)}. "
                 "Run step 1 again, or use --run to pick an earlier run.")
    monthly = C.read_table(folder / "data" / "dfm_monthly.csv", "M")
    quarterly = C.read_table(folder / "data" / "dfm_quarterly.csv", "Q")
    history = C.read_table(folder / "data" / "history.csv", "Q")
    origin = quarterly.index[-1]
    cutoff = C.cutoff_month(origin)
    print(f"Mixed-frequency DFM (A2), origin {origin}, monthly data published by the end of {cutoff}")

    monthly_growth, quarterly_growth = growth_rates(monthly, quarterly, cutoff)
    print(f"sample {monthly_growth.index[0]}-{monthly_growth.index[-1]}: "
          f"{monthly_growth.shape[1]} monthly and {quarterly_growth.shape[1]} quarterly series")
    growth = forecast_quarterly_growth(monthly_growth, quarterly_growth, origin)

    # log levels: last observed level plus cumulated growth
    log_path = {c: quarterly[c].loc[origin] + np.cumsum(growth[c]) for c in S["quarterly_series"]}
    paths = {
        "x_vol": {"median": log_path["x_vol"]},
        "m_vol": {"median": log_path["m_vol"]},
        "x_p": {"median": log_path["x_val"] - log_path["x_vol"]},     # price = value / volume
        "m_p": {"median": log_path["m_val"] - log_path["m_vol"]},
    }
    table = C.forecast_table("DFM", origin, history, paths)
    annual = C.annual_growth(table, history, origin)
    C.save_forecast(folder, "DFM", table, annual, history, origin)


def growth_rates(monthly: pd.DataFrame, quarterly: pd.DataFrame, cutoff: pd.Period):
    """Monthly and quarterly growth rates (100 x log change) on a common sample: from the
    first quarter in which every monthly series has a growth rate, to the cut-off."""
    columns = S["global_block"] + S["finland_block"]
    m = monthly[columns].diff() * 100
    q = (quarterly[S["quarterly_series"]].diff() * 100).iloc[1:]
    first = max(m[c].first_valid_index() for c in columns).asfreq("Q")
    first = max(first + 1, q.index[0])
    q = q.loc[first:]
    m = m.loc[first.asfreq("M", "start"):]
    m = m.reindex(pd.period_range(m.index[0], cutoff - 1, freq="M"))   # unpublished months are missing
    return m, q


def forecast_quarterly_growth(m: pd.DataFrame, q: pd.DataFrame, origin: pd.Period) -> dict[str, np.ndarray]:
    """Fit the factor model and return each quarterly series' forecast growth rates
    (log changes) for each forecast quarter (to Q4 of year + 3)."""
    from statsmodels.tsa.statespace.dynamic_factor_mq import DynamicFactorMQ

    # statsmodels takes one monthly array: the monthly series, then the quarterly series
    # placed in the last month of their quarter
    q_in_months = pd.DataFrame(np.nan, index=m.index, columns=q.columns)
    for quarter_, row in q.iterrows():
        month = quarter_.asfreq("M", "end")
        if month in q_in_months.index:
            q_in_months.loc[month] = row.to_numpy()
    data = np.column_stack([m.to_numpy(), q_in_months.to_numpy()])
    names = list(m.columns) + list(q.columns)

    # which factor each series loads on (statsmodels names numpy columns y1, y2, ...)
    factors = {}
    for i, c in enumerate(names):
        if c in S["global_block"]:
            factors[f"y{i + 1}"] = ["global"]
        elif c in S["finland_block"]:
            factors[f"y{i + 1}"] = ["finland"]
        else:
            factors[f"y{i + 1}"] = ["global", "finland"]

    # standardise with this sample's own means and standard deviations
    mean, sd = np.nanmean(data, axis=0), np.nanstd(data, axis=0)
    sd[~(sd > 0)] = 1.0
    model = DynamicFactorMQ((data - mean) / sd, k_endog_monthly=m.shape[1], factors=factors,
                            factor_orders=S["factor_var_lags"], idiosyncratic_ar1=True, standardize=False)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = model.fit(maxiter=S["em_max_iterations"], tolerance=S["em_tolerance"], disp=False)

    last_month = m.index[-1]
    quarters = C.forecast_quarters(origin)
    end_month = quarters[-1].asfreq("M", "end")
    forecast = pd.DataFrame(np.asarray(fit.forecast(steps=(end_month - last_month).n)) * sd + mean,
                            columns=names, index=pd.period_range(last_month + 1, end_month, freq="M"))
    return {c: np.array([forecast.loc[t.asfreq("M", "end"), c] / 100 for t in quarters])
            for c in q.columns}


if __name__ == "__main__":
    main()
