# Research and forecasting workflow

Built from docs/design/research-workflow.md with Tatu's decisions of 2026-12-08. This
page says how to use it; the design doc says why.

| # | decision | built as |
|---|---|---|
| 1 | pre-registration | two PRs per hypothesis; CI proves the order from git history |
| 2 | seasonal adjustment tool | parity with Statistics Finland's TRAMO/SEATS (method not sourced, see "SA parity"): X-13ARIMA-SEATS run with SEATS decomposition; STL only as fallback (see "SA parity" below) |
| 3 | own vs published SA | published SA where the source has it (`[OBS]`), own otherwise (`[MODEL]`) |
| 4 | targets | quarterly; from the first unpublished quarter to Q4 of year + 3 (now 2026Q4–2029Q4, 13 quarters); first set: QNA exports and imports of goods and services, volume and value, published SA |
| 5 | truth for scoring | both first release and latest release |
| 6 | headline metric | MASE plus 80% interval coverage |
| 7 | cadence | monthly round (`forecast-monthly` workflow) |
| 8 | multiple testing | design default: every registered test is reported, Holm adjustment within a family |
| 9 | ensemble | equal-weight mean; other weights only as registered hypotheses |

## 1. Hypotheses: register, then test

```
python scripts/new_hypothesis.py "<title>" --family <name>   # hypotheses/H-NNNN-<slug>.md
```

1. Fill in the frozen fields (statement, prediction, series, sample, transforms, test,
   decision_rule, alpha, family). Every series must be pinned. Open a PR with only this
   file. Merged = registered.
2. In a later PR add `analysis/H-NNNN.py`: no arguments, offline, reads only the
   registered series, writes every statistic with `datalayer.record(kind="model")`,
   including `<H-NNNN>.p_value`. Set `status = "tested"` and write the note.
3. `scripts/family_pvalues.py` records `<H-NNNN>.p_holm` (Holm within the family). Report
   the outcome against the decision rule, null results included.

`scripts/check_hypotheses.py` (in `verify`) fails: analysis code in the same PR as its
registration or before it on main; a frozen field changed without an `[[amendments]]`
entry; an edited or deleted amendment; a deleted hypothesis (use `status = "withdrawn"`);
results from `analysis/H-NNNN*.py` that name unregistered series. Front matter is TOML
between `+++` lines (stdlib `tomllib`, no new dependency).

## 2. Features and seasonal adjustment

`features/specs.toml` declares each feature (input series, panel selection, `sa =
"published" | "own" | "none"`, pipeline steps). `features.build(name)` computes it.
One-sided steps (`log`, `diff`, `sdiff`, `yoy`) never change past values when data are
added (tested). Own seasonal adjustment is two-sided, so such a feature is labelled
`[MODEL]` and `forecast_input()` refuses it; forecasts compute it inside each origin.
`unit_root_report()` gives ADF and KPSS side by side.

### SA parity with Statistics Finland

The decision asked for parity with Statistics Finland's TRAMO/SEATS in JDemetra+. That
Statistics Finland uses it is **not sourced** here: the stat.fi web-page quotes were
removed, because Statistics Finland facts may come only from the stat.fi API (Tatu,
2026-12-10). JDemetra+ needs Java and its own
workspace files, which this repo cannot run from a cloud session today. The closest
CI-runnable method is X-13ARIMA-SEATS with its SEATS decomposition: same ARIMA-model-based
signal extraction, but X-13's regARIMA instead of TRAMO for outliers and calendar
effects, so results are close to, not identical with, StatFin's. CI installs Ubuntu's
`x13as` package; the X-13 test fails rather than skips there. Where X-13 is missing
or fails, STL runs and the result's `method` says `stl` with the reason.

The first targets do not use own adjustment at all: StatFin publishes SA+WDA exports and
imports, so those are used as published.

## 3. Forecasts and scoring

| file | what | written by |
|---|---|---|
| `forecasting/targets.toml` | targets and the horizon rule | by hand (PR) |
| `forecasts/log.csv` | every round, append-only, one row per run x model x target x quarter | `scripts/run_forecasts.py` |
| `forecasts/backtest_summary.csv` | rolling-origin pseudo out-of-sample metrics on the latest vintage (flatters all models) | `scripts/backtest.py` |
| `forecasts/scores.csv`, `score_summary.csv` | logged forecasts scored against first and latest release | `scripts/score_forecasts.py` |

Models (all on log levels; points are medians in levels): benchmarks `naive`, `drift`;
members `ar` (ARIMA(p,1,0)+drift, p by AIC), `arima` (ARIMA(1,1,1)+drift), `ets`
(damped additive trend); `ensemble` = equal-weight mean of the members, intervals by
quantile averaging. Metrics per target x model x horizon: MASE, 80% and 95% coverage
(headline: MASE + 80% coverage), ME, MAE, RMSE, RMSE relative to naive, interval width,
Winkler score, directional accuracy, Diebold-Mariano p-value vs naive (HLN-corrected).

`scripts/check_forecast_log.py` (in `verify`) fails: an edited, reordered or deleted log
row; an input vintage not in `data/raw/`; an origin that is not the last published
quarter of that vintage; a new row that does not use the currently pinned vintage.

Monthly: `.github/workflows/forecast-monthly.yml` runs on the 15th. It appends a round only
when a newer vintage of an input has been promoted (promotion stays Tatu's
`promote-vintage` sign-off), then opens a PR. First-release scoring needs older vintages,
which accumulate in `data/raw/` from each promotion onward.

## Not built yet

- JDemetra+ TRAMO/SEATS itself (exact parity): needs Java + `jwsacruncher` in Actions.
- Monthly indicators (Customs, CPB world trade) as bridge regressors: the univariate
  models only change when the quarterly data change.
- Forecast figures in notes: a note citing a forecast or score needs a `results.json`
  entry from a script, like any other number.
