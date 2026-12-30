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
| `step1_data.py` | **every data source**: the requests are at the top (`SOURCES`) |
| `download.py` | the sources' web addresses, and the download and file-reading code |
| `settings.toml` | the model settings: variables, lags, draws, seed, factor blocks, CPB regions, publication delays |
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

Every run of step 1 gets its own folder, `runs/<origin>/<date>_<time>/`, for example
`runs/2026Q4/20270301_091500/`. Nothing earlier is overwritten, so an old forecast can
always be traced to its data. Steps 2 and 3 use the newest run unless told otherwise. To
put the runs elsewhere, set the environment variable `QUARTERLY_RUNS` to a folder.

```
downloads/            the files as downloaded, and manifest.json (URL, time,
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
| `--from-folder runs/2026Q3/<run>/downloads` | 1 | reuse files saved by an earlier run instead of downloading (offline, repeatable) |
| `--origin 2026Q3` | 1, 2, 3 | forecast as if at an earlier quarter (step 1), or choose which prepared origin to model (steps 2 and 3; default the newest). Origins before 2020Q3 run without the pandemic variance scaling |
| `--run 20270301_091500` | 2, 3 | use this run instead of the newest one |

### The forecast origin and the information set

The origin T is the latest quarter with national accounts data. Monthly indicators are
used up to the end of the second month after T, which is when the national accounts
for T come out. Each indicator is also cut by its own publication delay, set in
`settings.toml` under `[publication_delay_months]`. The delays are fixed numbers, so the
day step 1 is run does not change which months are used. If a file ends earlier than its
delay promises, step 1 says so.

If an indicator has no data for T yet, step 1 extends it to T with an AR(1) on its
quarterly changes, because the BVAR's estimation needs complete rows, and reports it. In
the simulation the BVAR draws those quarters anew for every path, so the bands include the
uncertainty about them (`draw_unpublished_quarters` in `settings.toml`).

The settings give the earliest first quarter as 2000Q1. The BVAR's sample starts in
2005Q1, when the UNIDO series of Finnish industrial production begins.

### How far to trust the bands

The BVAR's 10th to 90th percentile band should hold 80% of outcomes. In a backtest from
2013Q1 to 2026Q2 it held 90-99% for volumes, so those bands are too wide, and 64-74% for
prices, so those are too narrow. Read a price band as a lower bound on the uncertainty.

The estimated sum-of-coefficients setting `mu` is often close to its lower bound. The model
is then close to one in growth rates: levels are not pulled back towards each other, and
long-run paths mostly continue recent trends.

### When a download fails

If a series the BVAR needs fails, step 1 stops and names the series, the URL and the error.
If a series that only the factor model uses fails, step 1 says so and prepares the BVAR
without it; step 3 then refuses to run. A missing series is never filled in with anything
else.

Seen in December 2026: Finnish Customs (`uljas.tulli.fi`) refused requests from cloud
servers with HTTP 403 (factor model only), and the BIS data service (`stats.bis.org`)
answered HTTP 503 from 28 to 30 December (the BVAR needs its data). When the BIS service fails,
step 1 says so and takes the same series from the file BIS publishes for bulk download
(`data.bis.org/static/bulk/WS_EER_csv_flat.zip`, about 7 MB). The saved
`FI_BIS_EER_M.csv` then holds only the needed rows of that file, and `manifest.json` gives
the bulk file's address. The bulk file may be some days older than the data service.

## Where the models come from

These scripts are a self-contained copy of the models chosen in the model competition
of the research project, B1-CPB-L2 and A2. With the competition's own rules for
publication delays and unpublished quarters they give exactly the forecasts of the research
code (to 1e-12 in logs) on the same computer. Two rules differ here since 2026-12-29, when the project's owner asked for the review findings
to be fixed: the
competition inferred each delay from the day the file was downloaded, which dropped a
published quarter of world trade, and it treated the AR(1) extensions as observed. Over 54
past origins the change leaves the BVAR's average error about the same (0.5% higher;
`forecasts/quarterly_rules_backtest.py` in the research repository). That check
lives in the research repository, in `tests/test_quarterly_scripts.py`.

Results depend slightly on the computer: on another CPU, the BVAR's numbers can move in
the fourth decimal of the log (about 0.02%), because floating-point rounding steers the
hyperparameter search and the simulation a little differently. The single-threaded
settings in `common.py` keep repeated runs on one computer identical.
