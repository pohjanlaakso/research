# Finland DSGE: quarterly run

This folder stands on its own. Copy it anywhere, install the packages in
`requirements.txt`, and run the three steps. It estimates a small DSGE model of Finland on
the latest data and gives forecasts (trade volumes and prices, GDP) and six scenarios.

| step | script | what it does | time |
|---|---|---|---|
| 1 | `step1_data.py` | downloads 14 series and prepares the 17 observed variables and the calibration | about a minute |
| 2 | `step2_estimate.py` | estimates the parameters | over an hour on four cores; `--quick` about three minutes |
| 3 | `step3_results.py` | forecast and scenarios, tables and charts | about three minutes |

`--quick` replaces the full posterior by a normal approximation around the best-fitting
parameters. Use it for a first look, and the full run for figures you report.

## Setup (once)

You need Python 3.12. Inside this folder, run:

```
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

## Every quarter

Run after Statistics Finland and Eurostat have published the national accounts for the
quarter:

```
python step1_data.py
python step2_estimate.py
python step3_results.py
```

Every run of step 1 gets its own folder, `runs/<origin>/<date>_<time>/`; nothing is
overwritten. Steps 2 and 3 use the newest one, or the one named with `--origin` and `--run`.

```
downloads/   the files as downloaded, and manifest.json (URL, time, vintage, sha256)
data/        levels.csv, calibration.json, info.json
posterior/   draws.npz, parameters.csv
results/     forecast.csv, scenarios.csv, forecast.png, scenarios.png
```

Step 1 options: `--from-folder <run>/downloads` reuses saved files; `--origin 2026Q3` works as
if at an earlier quarter (with today's revised data). A failed download stops step 1; nothing
is filled in. If the BIS data service (`stats.bis.org`) fails, as it did from 28 to 30 December
2026, step 1 says so and takes the same series from the file BIS publishes for bulk download
(`data.bis.org/static/bulk/WS_EER_csv_flat.zip`, about 7 MB). The saved BIS files then hold only
the needed rows of that file, and `manifest.json` gives its address.

## Reading the results

- **Forecast.** Use the BVAR in `quarterly/` as the forecast. This model is about as accurate
  on trade, not better. Its price bands are too narrow: they held fewer than 80% of
  outcomes in the backtest.
- **Scenarios** are percent deviations from baseline (100 times the log deviation). People in the model are surprised each
  quarter by the path imposed. The ECB does not react to the euro, demand or energy.
- **Elasticities.** The data say little about the long-run price elasticity of imports and about
  labour supply. Scenario results hardly depend on them.
- **Stickiness.** Taken literally, estimated prices and wages change very rarely. Read this as
  a weak response of inflation to slack, not as a measured frequency.

The model's equations and choices are in `findsge/README.md` of the research repository. The
files in `findsge/`, `dsge/` and `download.py` are exact copies from there; do not edit them here.
