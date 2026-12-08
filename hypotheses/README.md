# Hypothesis registry

One file per hypothesis, `H-NNNN-<slug>.md`, written by
`python scripts/new_hypothesis.py "<title>" --family <name>`.

1. **Register**: a PR that adds only the hypothesis file. Merged to `main` = registered.
2. **Test**: a later PR adds `analysis/H-NNNN.py` (runs with no arguments, offline, reads
   only the registered series, records statistics with `datalayer.record(kind="model")`,
   including `<H-NNNN>.p_value`), sets `status = "tested"`, and adds the note.
3. **Report**: the note states the outcome against the registered decision rule, null
   results included, using the Holm-adjusted p-value from `scripts/family_pvalues.py`.

`scripts/check_hypotheses.py` (run by `verify`) enforces the order and the frozen fields.
Details: docs/forecasting.md, part 1. Exploratory work goes in `explore/` and may only be
reported as `[INTERP]` "suggests H-NNNN for registration".
