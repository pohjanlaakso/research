# Quarterly forecast of Finland's foreign trade

This folder stands on its own. It needs no other code: copy it anywhere, install the
packages in `requirements.txt`, and run the three steps. It forecasts export and import
**volumes** and **prices** from the next quarter to Q4 of the third year after it. That
is 13 quarters from a Q3 origin and 16 from a Q4 origin.

| step | script | what it does | time |
|---|---|---|---|
| 1 | `step1_data.py` | downloads the data, tidies it, cuts it to what was published by the forecast date, builds each model's inputs | a few minutes |
| 2 | `step2_bvar.py` | Bayesian VAR **B1-CPB-L2** (best on volumes): median and 10th/90th percentiles | ~5 s |
| 3 | `step3_dfm.py` | mixed-frequency dynamic factor model **A2** (best on prices): point forecasts | ~10 s |

| file | contents |
|---|---|
| `step1_data.py` | **every data source**: the URLs and requests are at the top (`SOURCES`), the download and file-reading code at the bottom |
| `settings.toml` | the model settings: variables, lags, draws, seed, factor blocks, CPB regions, publication lags |
| `common.py` | shared plumbing: folders, file formats, output tables, charts |
| `requirements.txt` | the Python packages |

## Setup (once)

You need Python 3.12. Inside this folder, run:

```
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

## Every quarter

Run these after Statistics Finland publishes the quarterly national accounts, about two
months after the quarter ends:

```
python step1_data.py
python step2_bvar.py
python step3_dfm.py
```

Everything goes to `runs/<origin>/`, for example `runs/2026Q4/`. To put it elsewhere,
set the environment variable `QUARTERLY_RUNS` to a folder.

```
downloads/            the files exactly as downloaded, and manifest.json (URL, time,
                      vintage and sha256 of each)
data/
  bvar_quarterly.csv  the ten BVAR variables, log levels
  dfm_monthly.csv     the fifteen monthly indicators, log levels, as published by the cut-off
  dfm_quarterly.csv   export/import volumes and values, log levels
  history.csv         observed targets, for the tables and charts
  info.json           data sources, publication delays, trade weights and
                      input-output year used, quarters extended
forecasts/
  BVAR.csv, DFM.csv                 one row per variable and quarter: median (p10, p90),
                                    growth on a year earlier, units
  BVAR_annual.csv, DFM_annual.csv   annual growth of the annual mean of quarters
  BVAR.png, DFM.png                 charts (if matplotlib is installed)
  BVAR_hyperparameters.json         prior tightness chosen by the marginal likelihood
```

Units: volumes are in EUR million at reference-year 2015 prices, seasonally adjusted.
Prices are implicit deflators (value / volume), with 2015 = 100.

### Options

| option | script | meaning |
|---|---|---|
| `--from-folder runs/2026Q3/downloads` | 1 | reuse files saved by an earlier run instead of downloading (offline, repeatable) |
| `--origin 2026Q3` | 1, 2, 3 | forecast as if at an earlier quarter (step 1), or choose which prepared origin to model (steps 2 and 3; default the newest). Origins before 2020Q3 run without the pandemic variance scaling |

### The forecast origin and the information set

The origin T is the latest quarter with national accounts data. Monthly indicators are
used up to the end of the second month after T, which is when the national accounts
for T come out. Each indicator is also cut by its own publication delay, measured from
the release date the source states (Statistics Finland, Eurostat) or else from the
download date (Customs, CPB, UNIDO, BIS). A failed run keeps its files in
`runs/downloads_<date>_<time>/`.

Running later in the quarter does not add months after the cut-off. Running very early
in a month, before a series' monthly release, can make its delay look one month longer,
so one month is dropped. If in doubt, check `release_lag_months` in `info.json`.

If an indicator has no data for T yet, step 1 extends it to T with an AR(1) on its
quarterly changes, because the BVAR needs complete rows. Step 1 reports each series it
extends.

### When a download fails

Step 1 stops and names the series, the URL and the error. It never fills in a missing
series with anything else. On 2026-12-21, Finnish Customs (`uljas.tulli.fi`) refused
requests from GitHub's servers with HTTP 403; downloads from there worked on
2026-12-08. Customs data feed only the factor model.

## Where the models come from

These scripts are a self-contained copy of the models chosen in the model competition
of the research project, B1-CPB-L2 and A2. On the competition's data they give exactly
the forecasts of the research code (to 1e-12 in logs) on the same computer. That check
lives in the research repository, in `tests/test_quarterly_scripts.py`.

Results depend slightly on the computer: on another CPU, the BVAR's numbers can move in
the fourth decimal of the log (about 0.02%), because floating-point rounding steers the
hyperparameter search and the simulation a little differently. The single-threaded
settings in `common.py` keep repeated runs on one computer identical.
