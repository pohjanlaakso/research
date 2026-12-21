# Run the B1-CPB Bayesian VAR on your own computer

`scripts/run_bvar_local.py` estimates B1-CPB (the round-three incumbent: B1 with
BIS-weighted CPB regional import volumes as foreign demand) on the pinned data in
`data/raw/` and prints and plots the export and import volume forecasts. It calls the
repository's own code (`forecasting.competition.data.full_data` and
`forecasting.competition.round3.origin_r3`), so it is the same model, data handling and
random seed as the backtest. It writes nothing to `results/` or `forecasts/`.

Once the repository is cloned and the packages are installed, everything runs offline.

## Setup (once)

You need Python 3.12 (the version CI uses; the pinned numpy, pandas and scipy wheels
exist for it) and git.

```
git clone https://github.com/pohjanlaakso/research.git
cd research
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt matplotlib
```

`matplotlib` is only for the chart; without it the script still prints the tables (or
pass `--no-plot`).

## Run

```
python scripts/run_bvar_local.py
```

It takes a few seconds. Output:

- the posterior median and the 10th and 90th percentiles of each quarter, 13 quarters
  ahead, in EUR million at reference-year 2015 prices, seasonally adjusted (the units of
  the published national accounts series), with growth on a year earlier;
- annual growth of the median path;
- `bvar_output/b1cpb_<origin>_<window>.csv` and `.png`.

Options:

| option | meaning |
|---|---|
| `--origin 2025Q4` | forecast from an earlier quarter (default: the latest quarter with national accounts data). Pseudo-real-time, as in the backtest: monthly indicators are cut at what was published by then, but the national accounts are the latest (revised) vintage |
| `--window rolling` | estimate on the last 40 quarters instead of all quarters since 2000 |
| `--out <folder>` | where to save the CSV and PNG (default `bvar_output/`) |
| `--no-plot` | skip the chart |

Numbers match the recorded backtest when numpy uses OpenBLAS (the default pip wheels do);
with another BLAS library they can differ in the last decimals.

## Newer data

The script uses whatever is pinned in `data/series.toml`. To get a newer vintage, pull
`main` after a `promote-vintage` PR has merged (see `docs/data-layer.md`); `git pull`
is the only step that needs a network.

## What the model is

The specification is in `forecasting/competition/settings.toml` `[models.B1]` and
`forecasting/competition/settings_r3.toml` `[models.B1-CPB]`; a plain-language primer is
published separately.
