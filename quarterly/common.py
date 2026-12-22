"""Shared helpers of the quarterly forecast scripts: folders, settings, reading and
writing the prepared data, and the forecast tables every model writes.

Nothing here is a modelling choice; those are in settings.toml and the step scripts.
"""
from __future__ import annotations

import os

# The recorded results were computed with single-threaded OpenBLAS on the Haswell kernel;
# other settings change the last decimals, so both override any shell setting.
# Must be set before numpy is imported. (Haswell needs a CPU with AVX2, any x86 PC
# from about 2014 on.)
for _name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_name] = "1"
os.environ["OPENBLAS_CORETYPE"] = "Haswell"

import json  # noqa: E402
import sys  # noqa: E402
import tomllib  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
# one sub-folder per forecast origin, git-ignored (QUARTERLY_RUNS overrides, e.g. in tests)
RUNS = Path(os.environ.get("QUARTERLY_RUNS", REPO / "quarterly_runs"))

if str(REPO) not in sys.path:             # so that `import datalayer` works from anywhere
    sys.path.insert(0, str(REPO))

SETTINGS = tomllib.loads((HERE / "settings.toml").read_text(encoding="utf-8"))


# ----------------------------------------------------------------------------- dates
def quarter(text: str) -> pd.Period:
    return pd.Period(text, freq="Q")


def cutoff_month(origin: pd.Period) -> pd.Period:
    """The month in which the forecast for origin T is made: national accounts for T
    are out at the end of the second month after T."""
    return origin.asfreq("M", how="end") + SETTINGS["timing"]["cutoff_months_after_quarter"]


def forecast_quarters(origin: pd.Period) -> pd.PeriodIndex:
    """T+1 to Q4 of (year of T+1) + years_ahead."""
    last = pd.Period(f"{(origin + 1).year + SETTINGS['timing']['years_ahead']}Q4", freq="Q")
    return pd.period_range(origin + 1, last, freq="Q")


# ----------------------------------------------------------------------------- folders
def run_folder(origin: pd.Period | str) -> Path:
    return RUNS / str(origin)


def latest_run() -> Path:
    """The run folder of the newest origin that step 1 has prepared."""
    done = sorted(p for p in RUNS.glob("*Q*") if (p / "data" / "info.json").exists())
    if not done:
        sys.exit("No prepared data found. Run step 1 first:  python quarterly/step1_data.py")
    return done[-1]


def pick_run(origin: str | None) -> Path:
    folder = run_folder(quarter(origin)) if origin else latest_run()
    if not (folder / "data" / "info.json").exists():
        sys.exit(f"{folder} has no prepared data. Run step 1 for that origin first.")
    return folder


# ----------------------------------------------------------------------------- CSV files
# Numbers are written with 17 significant digits so that reading them back gives exactly
# the same floating-point values (the forecasts must not depend on a round trip).
def write_table(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    out = df.copy()
    out.index = out.index.astype(str)
    out.to_csv(path, float_format="%.17g", index_label="period")


def read_table(path: Path, freq: str) -> pd.DataFrame:
    df = pd.read_csv(path, index_col="period")
    df.index = pd.PeriodIndex(df.index, freq=freq)
    return df.astype(float)


def write_json(obj, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


# ----------------------------------------------------------------------------- forecast tables
VARIABLES = {   # model column -> (name in the output, units)
    "x_vol": ("export volume", "EUR million, reference year 2015 prices, seasonally adjusted"),
    "m_vol": ("import volume", "EUR million, reference year 2015 prices, seasonally adjusted"),
    "x_p": ("export price", "implicit deflator, 2015 = 100"),
    "m_p": ("import price", "implicit deflator, 2015 = 100"),
}


def to_level(column: str, log_values) -> np.ndarray:
    """Model log levels to published units: volumes in EUR million, prices as 2015 = 100."""
    scale = 100.0 if column in ("x_p", "m_p") else 1.0
    return np.exp(np.asarray(log_values, dtype=float)) * scale


def forecast_table(model: str, origin: pd.Period, history: pd.DataFrame,
                   paths: dict[str, dict[str, np.ndarray]]) -> pd.DataFrame:
    """One row per variable and forecast quarter.

    history: quarterly log levels up to the origin (columns as in VARIABLES).
    paths:   {column: {"median": log path, "p10": ..., "p90": ...}}; p10/p90 optional.
    Growth on a year earlier is that of the median path (observed history where the
    year-earlier quarter is not a forecast).
    """
    quarters = forecast_quarters(origin)
    rows = []
    for col, bands in paths.items():
        name, units = VARIABLES[col]
        median = pd.Series(to_level(col, bands["median"]), index=quarters)
        observed = pd.Series(to_level(col, history[col].loc[:origin].dropna()),
                             index=history[col].loc[:origin].dropna().index)
        level = pd.concat([observed, median])
        year_ago = level.reindex(quarters - 4).to_numpy()
        for i, q in enumerate(quarters):
            rows.append({
                "model": model, "origin": str(origin), "variable": name, "quarter": str(q),
                "step": i + 1, "median": median.iloc[i],
                "p10": to_level(col, bands["p10"][i]) if "p10" in bands else np.nan,
                "p90": to_level(col, bands["p90"][i]) if "p90" in bands else np.nan,
                "yoy_pct": (median.iloc[i] / year_ago[i] - 1) * 100, "units": units,
                "log_median": float(bands["median"][i]),
            })
    return pd.DataFrame(rows)


def annual_growth(table: pd.DataFrame, history: pd.DataFrame, origin: pd.Period) -> pd.DataFrame:
    """Annual % change of the annual mean of quarters (observed quarters up to the
    origin, then the median forecast), for the years the forecast reaches. For prices
    this is the mean of the quarterly deflators, as in the final report (not annual
    value / annual volume, which can differ slightly)."""
    out = {}
    for col, (name, _) in VARIABLES.items():
        f = table[table["variable"] == name]
        if f.empty:
            continue
        h = history[col].loc[:origin].dropna()
        level = pd.concat([pd.Series(to_level(col, h), index=h.index),
                           pd.Series(f["median"].to_numpy(), index=pd.PeriodIndex(f["quarter"], freq="Q"))])
        counts = level.groupby(level.index.year).count()
        means = level.groupby(level.index.year).mean()[counts == 4]
        previous = means.reindex(means.index - 1).to_numpy()      # the calendar year before, if complete
        growth = (means / previous - 1) * 100
        out[name] = growth[growth.index >= origin.year]
    return pd.DataFrame(out).T.rename_axis("variable")


def save_forecast(folder: Path, model: str, table: pd.DataFrame, annual: pd.DataFrame,
                  history: pd.DataFrame, origin: pd.Period) -> None:
    """Write forecasts/<model>.csv, <model>_annual.csv and, if matplotlib is installed,
    <model>.png, and print the tables."""
    out = folder / "forecasts"
    out.mkdir(parents=True, exist_ok=True)
    table.to_csv(out / f"{model}.csv", index=False)      # full precision
    annual.to_csv(out / f"{model}_annual.csv", float_format="%.3f")

    pd.set_option("display.width", 140)
    for name, g in table.groupby("variable", sort=False):
        print(f"\n{model}: {name} ({g['units'].iloc[0]})")
        show = g[["quarter", "median", "p10", "p90", "yoy_pct"]].dropna(axis=1, how="all")
        print(show.to_string(index=False, float_format=lambda v: f"{v:,.1f}"))
    print(f"\n{model}: annual growth, % (annual mean of quarters; observed where available)")
    print(annual.to_string(float_format=lambda v: f"{v:+.1f}"))
    print(f"\nsaved {out / (model + '.csv')} and {out / (model + '_annual.csv')}")
    _plot(out / f"{model}.png", model, table, history, origin)


def _plot(path: Path, model: str, table: pd.DataFrame, history: pd.DataFrame, origin: pd.Period) -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("(no chart: `pip install matplotlib` to get one)")
        return
    fig, axes = plt.subplots(2, 2, figsize=(12, 7.5))
    for ax, (col, (name, units)) in zip(axes.flat, VARIABLES.items()):
        g = table[table["variable"] == name]
        h = history[col].loc[origin - 39:origin].dropna()
        x_hist = h.index.to_timestamp()
        x_fc = pd.PeriodIndex(g["quarter"], freq="Q").to_timestamp()
        y_hist = to_level(col, h)
        ax.plot(x_hist, y_hist, color="#1f3a5f", lw=1.8, label="observed")
        if g["p10"].notna().all():
            ax.fill_between(x_fc, g["p10"], g["p90"], color="#d9822b", alpha=0.25, lw=0,
                            label="10th to 90th percentile")
        ax.plot(x_hist[-1:].append(x_fc), np.r_[y_hist[-1:], g["median"]], color="#d9822b",
                lw=1.8, label="median forecast")
        ax.set_title(f"{name.capitalize()} ({units.split(',')[0]})", fontsize=10)
        ax.grid(alpha=0.3)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0, 0].legend(frameon=False, fontsize=8, loc="upper left")
    fig.suptitle(f"{model} forecast from {origin}", fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print(f"saved {path}")
