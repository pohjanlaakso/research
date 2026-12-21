# Quarterly forecast run

Three scripts that make the Finland foreign-trade forecast once a quarter, after
Statistics Finland publishes the quarterly national accounts (about two months after
the quarter ends). Each forecasts export and import **volumes** and **prices** from the
next quarter to Q4 of the third year after it (13 quarters from a Q3 origin, 16 from a Q4
origin).

| step | script | what it does | time |
|---|---|---|---|
| 1 | `step1_data.py` | downloads the data, tidies it, cuts it to what was published by the forecast date, builds each model's inputs | a few minutes (downloads) |
| 2 | `step2_bvar.py` | Bayesian VAR **B1-CPB-L2** (the baseline; best on volumes): median and 10th/90th percentiles | ~5 s |
| 3 | `step3_dfm.py` | mixed-frequency dynamic factor model **A2** (best on prices): point forecasts | ~10 s |

All settings (series, variables, lags, draws, seed, factor blocks, CPB regions) are in
[`settings.toml`](settings.toml). Shared plumbing (folders, file formats, output tables,
charts) is in [`common.py`](common.py).

## Setup (once)

Python 3.12, from the repository root:

```
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt matplotlib
```

## Every quarter

```
git pull
python quarterly/step1_data.py
python quarterly/step2_bvar.py
python quarterly/step3_dfm.py
```

Everything goes to `quarterly_runs/<origin>/` (git-ignored), for example
`quarterly_runs/2026Q4/`:

```
downloads/            the files as downloaded (step 1)
data/
  bvar_quarterly.csv  the ten BVAR variables, log levels
  dfm_monthly.csv     the fifteen monthly indicators, log levels, as published by the cut-off
  dfm_quarterly.csv   export/import volumes and values, log levels
  history.csv         observed targets, for the tables and charts
  info.json           where every series came from (URL, vintage, sha256), publication
                      delays, trade weights and input-output year used, quarters extended
forecasts/
  BVAR.csv, DFM.csv                 one row per variable and quarter: median (p10, p90),
                                    growth on a year earlier, units
  BVAR_annual.csv, DFM_annual.csv   annual growth of the annual mean of quarters
  BVAR.png, DFM.png                 charts (if matplotlib is installed)
  BVAR_hyperparameters.json         prior tightness chosen by the marginal likelihood
```

Units: volumes in EUR million at reference-year 2015 prices, seasonally adjusted;
prices as implicit deflators (value / volume), 2015 = 100.

### Options

| option | script | meaning |
|---|---|---|
| `--pinned` | 1 | use the verified vintages in `data/raw/` instead of downloading (offline; what the research used) |
| `--origin 2026Q3` | 1, 2, 3 | forecast as if at an earlier quarter (step 1), or pick which prepared origin to model (steps 2 and 3; default the newest). Origins before 2020Q3 run without the pandemic variance scaling |

### The forecast origin and the information set

The origin T is the latest quarter with national accounts data. Monthly indicators are
used up to the end of the second month after T (the month the national accounts for T
come out), each minus its publication delay. In download mode the delay is measured from
the download date (or the release date the source states), the same rule the backtests
used for each pinned vintage. Running later in the quarter does not add months after the
cut-off; running very early in a month, before a series' monthly release, can make its
delay look one month longer and drop one month. Run step 1 after the national accounts
release, as usual, and check `release_lag_months` in `info.json` if in doubt.

If an indicator has no data for T yet, step 1 extends it to T with an AR(1) on its
quarterly changes (the BVAR needs complete rows) and says so.

### When a download fails

Step 1 stops and names the series, the URL and the error: it never fills in a missing
series with something else. The requests are the ones in `data/series.toml`, shared
with the repository's data layer. On 2026-12-21 every series downloaded from GitHub
Actions except Finnish Customs (`FI_TULLI_*`, HTTP 403 from GitHub's servers; it worked
on 2026-12-08). Customs data feed only the factor model.

## Checking the scripts

`tests/test_quarterly_scripts.py` runs the three steps on the pinned data at origin
2026Q3 and checks that they reproduce the recorded competition forecasts
(`forecasts/competition/r3b_expanding.csv` for B1-CPB-L2, `r2_expanding.csv` for A2) to
1e-12 in logs. The numbers depend on the exact library versions in `requirements.txt`
and on single-threaded OpenBLAS (set in `common.py`).

## Where the models come from

B1-CPB-L2: `forecasting/competition/settings_r3.toml` `[models.B1-CPB]` and
`settings_r3b.toml` `[models.B1-CPB-L2]`. A2: `forecasting/competition/settings.toml`
`[models.A2]`. The scripts here are a clean rewrite of the same computations
(`forecasting/competition/data.py`, `round3.py`, `round2.py`), checked by the test above.
