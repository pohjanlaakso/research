# Design proposal: research chain, features, forecast evaluation, ensemble

Status: **decided 2026-12-08, built** (see docs/forecasting.md for the decisions and how to use it). Decisions for Tatu are
collected in the last section; each part gives a recommendation and its trade-offs.

The proposal reuses what already exists: pinned vintages in `data/series.toml`, the
sha-checked `data/raw/` archive (older vintages stay in `MANIFEST.sha256`),
`datalayer.load()` / `datalayer.record(kind="observed"|"model")`, the claims log, the
`[OBS]`/`[MODEL]`/`[INTERP]` labels and the `verify` job (docs/zero-trust.md). The
common idea in all four parts: **write the plan down and commit it before seeing the
answer, then let CI check that the answer came from that plan.**

This document contains no data figures and no literature citations. Where a method
choice would rest on a published finding, it is marked *(to source)*: that claim gets
an evidence block in `notes/evidence/` before it is used in a note.

---

## 1. Research chain: hypothesis → data → test → result

### Proposed layout

```
hypotheses/H-0001-<slug>.md     pre-registration (front matter + short rationale)
analysis/H-0001.py              the test; runs with no args, offline; writes results
notes/H-0001-<slug>.md          the write-up, labelled [OBS]/[MODEL]/[INTERP]
```

Hypothesis front matter (the part that is frozen):

```yaml
id: H-0001
statement: "<one sentence, falsifiable>"
prediction: "<sign / size / ranking the hypothesis implies>"
series: [<IDs from data/series.toml>]       # must be pinned at registration
sample: "<periods>"                          # fixed before the test runs
transforms: "<e.g. log diff, SA as published>"
test: "<e.g. OLS with HAC SE; Granger; Diebold-Mariano>"
decision_rule: "<e.g. reject H0 if p < alpha, alpha fixed here>"
alternatives_considered: "<what would also explain it>"
status: registered | tested | amended | withdrawn
registered_commit: <filled by CI/script>
```

### Flow

1. **Register.** `python scripts/new_hypothesis.py "<title>"` writes the file. A PR adds
   it with no analysis code and no results. Merged to `main` = registered.
2. **Data.** If a series is missing, it goes through the existing fetch-vintage /
   promote-vintage flow first. An unpinned series blocks the test (no substitutes).
3. **Test.** A second PR adds `analysis/H-0001.py`. It reads only the series and sample
   named in the registration and records every statistic with
   `datalayer.record(..., kind="model")` (estimates, p-values, test statistics are model
   output). Descriptive inputs stay `kind="observed"`.
4. **Result.** The note states the outcome against the pre-registered decision rule,
   including null results. `status` moves to `tested`; the registration block itself is
   not edited.

### New CI checks (in `verify`)

- `hypotheses/*.md`: the frozen fields of a `registered` hypothesis must hash the same
  as at its registering commit on `main`. A change needs an `amendments:` entry (date,
  reason) and the note must say the test was amended after registration.
- `analysis/H-*.py` may only be added in a PR where its hypothesis is already on `main`
  (checked from git history, so the order is provable, not asserted).
- Every result written by `analysis/H-*.py` must name only series listed in the
  registration.
- Existing checks then apply unchanged: recompute, support judge, claims log.

### Trade-offs

| option | for | against |
|---|---|---|
| **A. Two PRs (register, then test)** — recommended | order is provable from `main`; cheap | one extra PR per hypothesis |
| B. One PR, registration commit before analysis commit | faster | commit order on a branch can be rewritten; weaker guarantee |
| C. Free-form notes, no registration | fastest | forking paths: no way to tell a planned test from a found one |

Exploratory work stays allowed: an `explore/` folder whose output may never be labelled
as a tested hypothesis, only as `[INTERP]` "suggests H-xxxx for registration".

---

## 2. Feature engineering: trend, seasonal, stochastic

### Principles

1. **Published vs own adjustment.** A seasonally adjusted figure published by the
   source (e.g. the SA/WDA variants in `FI_QNA_EXP_Q`, `FIN_UNIDO_IIP_SA_M`) is
   `[OBS]`. Any trend, seasonal factor or cycle we estimate is `[MODEL]`. Never adjust
   an already adjusted series again.
2. **No look-ahead.** Two-sided filters (STL, X-13, HP) revise the past when data are
   added. For forecasting, every feature is computed **inside each forecast origin**
   using only data available at that origin. A test fails any feature function that
   changes earlier values when future data are appended, unless it is declared
   two-sided and then it is barred from forecasting inputs.
3. **Declarative and reproducible.** Features are specified, not hand-coded per note.

### Proposed layout

```
features/specs.toml      one block per feature: input series, pipeline, parameters
features/pipeline.py     pure functions: log, diff, seasonal_diff, yoy, deflate,
                         stl, x13 (optional), calendar regressors, unit_root_report
features/cache/          derived parquet keyed by sha256(spec + input vintages); git-ignored
```

Example spec:

```toml
[feature.FI_GOODS_EXP_VOL_SA]
input = "FI_TULLI_IDX_EXP_M"        # volume index, total
select = { index_type = "2", product = "" }
pipeline = ["log", "stl(period=12, robust=true)", "keep=trend+remainder"]
two_sided = true                    # => not allowed as a forecast input
```

### Components and methods

| component | recommended | alternatives | note |
|---|---|---|---|
| seasonal + trend (monthly, quarterly) | **STL / MSTL** (statsmodels) | X-13ARIMA-SEATS (needs the Census `x13as` binary); TRAMO-SEATS via JDemetra+ (Java) | STL is pure Python and transparent; X-13 / TRAMO-SEATS only if we must match official SA practice *(to source which method StatFin / Customs use)* |
| calendar | working-day and Easter regressors from a Finnish holiday calendar | none (rely on published WDA series) | needs a holiday calendar library or our own table, with an evidence block |
| stochastic trend | **ADF + KPSS jointly**, reported side by side; seasonal unit roots only if needed | Phillips-Perron, Zivot-Andrews (break) | the report decides the default differencing per series and is stored as a `[MODEL]` result |
| breaks / outliers | a `data/breaks.toml` registry (date, series, reason, evidence link); additive/level-shift dummies | automatic outlier detection (X-13) | every break date needs a source, so none is entered from memory |
| prices vs volumes | deflate values with the matching price index to get volumes; terms of trade = export price / import price | use only published volume series | applies to Tulli unit value indices and QNA implicit prices |
| mixed frequency | monthly Customs data aggregated to quarters as bridge regressors for quarterly QNA/BoP | MIDAS | bridge first, MIDAS later if needed |

**Dependency:** this needs `statsmodels` (and `scipy`) in `requirements`; currently not
installed. X-13 or JDemetra+ would add a binary or Java runtime to CI. See decisions.

---

## 3. Forecast error tracking

### Forecast log (append-only)

```
forecasts/log.csv      one row per (run, model, target, origin, horizon)
  run_id, created_utc, commit, model, target_series, target_select,
  origin_period, target_period, horizon, point, lo80, hi80, lo95, hi95,
  input_vintages (ID@vintage;...), produced_by
forecasts/scores.csv   written by scripts/score_forecasts.py when outcomes exist
  run_id, model, target, horizon, actual_first, actual_latest, error_first, error_latest, ...
```

- A forecast enters `log.csv` through a PR merged to `main` **before** the target
  period is published. CI checks the log is append-only (no row edited or deleted) and
  that every `input_vintages` entry is a vintage in `MANIFEST.sha256`.
- Scoring recomputes from `data/raw/`, so scores are re-derivable like any result.

### Two evaluations

| | what | when available |
|---|---|---|
| **Pseudo out-of-sample** (rolling origin) | re-estimate at each past origin on the latest vintage, forecast h steps, score | now, for model selection |
| **Real-time** | the logged forecasts, scored against the first release and the latest release | grows from the first logged run; older vintages accumulate in `data/raw/` from the first promotion onward |

Pseudo out-of-sample on the latest vintage flatters every model (revised data were not
known at the time); the real-time log is the honest record. Both are reported, clearly
labelled. Historical real-time vintages from the sources themselves are not assumed to
exist: whether StatFin, Customs or others archive past releases is to be checked
*(to source)*.

### Metrics (per target × horizon × model)

| metric | why | caveat |
|---|---|---|
| ME (bias) | systematic over/under-forecasting | — |
| MAE, RMSE | scale-dependent accuracy; RMSE penalises large misses | only comparable within a target |
| **MASE** (scaled by in-sample seasonal-naive MAE) | comparable across targets; headline | — |
| relative RMSE vs benchmark (Theil's U style) | "does the model beat naive?" in one number | — |
| directional accuracy (sign of change) | what users often care about | noisy with few origins |
| interval coverage at 80% and 95%, interval width, interval (Winkler) score | calibration of uncertainty | needs intervals from every model |
| Diebold-Mariano test vs benchmark | is a difference more than noise | small samples: use the small-sample correction *(to source)* |

MAPE is **not** used: the trade balance and current account cross zero.

**Benchmarks**, always run alongside every model: naive (random walk), seasonal naive,
drift, an automatic AR(p) on the transformed series, and ETS. A model is only reported
as useful relative to these.

**Reporting:** `scripts/forecast_report.py` writes a table and chart per target into
`claims/reports/` style weekly output; scores enter notes as `[MODEL]` results.

---

## 4. Ensemble

| option | for | against |
|---|---|---|
| **Equal-weight mean (or median) of the non-benchmark models** — recommended start | no weights to estimate; robust with few evaluation points | ignores known-bad models |
| trimmed mean | robust to one broken model | needs ≥ 4 members |
| inverse-MSE weights from the rolling-origin window | rewards recent accuracy | weights are noisy with short windows; must be computed only from errors known at the origin |
| stacking / regression weights | flexible | over-fits with the sample sizes we will have early on |

The ensemble is just another model in `forecasts/log.csv` and is scored against the same
benchmarks, including its own members. Interval forecasts for the ensemble: combine
member quantiles (quantile averaging); coverage is tracked like any model's. Weighting
schemes beyond equal weights are introduced as registered hypotheses (part 1), so the
choice is tested, not assumed.

---

## Suggested build order

1. `statsmodels` dependency; `features/` with STL, unit-root report, no-look-ahead test.
2. Forecast log, benchmarks, scoring script and CI checks (append-only, vintages exist).
3. First targets with benchmarks only, then one or two real models, then the equal-weight
   ensemble.
4. Hypothesis registry and its CI checks (can run in parallel with 2–3).

Each step is its own PR with the usual checks.

## Decisions for Tatu

1. **Pre-registration strictness:** two PRs (register, then test) — recommended — or one
   PR with commit order.
2. **Dependencies:** add `statsmodels` + `scipy` (recommended). Add X-13 (`x13as`) or
   JDemetra+ now, later, or never? Recommended: later, only if official-method matching
   is needed.
3. **Own vs published SA:** use published SA where it exists, own STL otherwise
   (recommended), or always own (one consistent method)?
4. **First forecast targets and frequency.** Suggestion: Finland goods exports and
   imports, value and volume (Customs, monthly) and QNA exports/imports volume
   (quarterly). Which, and which horizons?
5. **"Truth" for scoring:** first release, latest release, or both with one as headline?
   Recommended: both; headline on first release for real-time accuracy.
6. **Headline metric for ranking models:** MASE plus 80% coverage (recommended), or
   relative RMSE?
7. **Forecast cadence:** a forecast round after each Customs monthly release, or
   quarterly only?
8. **Multiple testing:** report all registered tests (recommended) and adjust p-values
   within a family of hypotheses (e.g. Holm), or leave adjustment to the note?
9. **Ensemble:** start with equal weights (recommended) and treat other weightings as
   hypotheses to test?
