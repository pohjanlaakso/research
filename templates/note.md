---
title: {title}
question: {question}
author: {author}
created: {created}
status: draft
series: []        # series IDs from data/series.toml used in this note
results: []       # result IDs from results/results.json cited in this note
---

# {title}

<!--
How to write this note (comments are not linted; delete them when done):

Every statement that carries a number, a date or a citation starts with a label,
and the label covers the text after it until the next label or the end of the
paragraph / list item / table:

  [OBS]    observed data: a published figure, or a mechanical transform of one
           (level, yoy_pct, diff) recorded in results/results.json with kind "observed"
  [MODEL]  model output: anything estimated, forecast, simulated or fitted,
           recorded with kind "model"
  [INTERP] interpretation: your reading of the above. It may restate numbers
           already backed above; it never introduces a new one.

Numbers come only from results/results.json (datalayer.record). URLs only with a
Source / Retrieved / quote block in notes/evidence/. Headings are not labelled,
but any number or year in them still has to be backed.

Before finishing: claim linter, verifier, scripts/log_claims.py (see CLAUDE.md).
-->

## Question

{question}

## Data

<!-- One bullet per figure, each one [OBS]. Name the series and period in words. -->

- [OBS] ...

## Model output

<!-- Delete this section if no model was run. Say what the model is and where its
code is (the result's produced_by). -->

- [MODEL] ...

## Interpretation

- [INTERP] ...

## Data gaps

<!-- Required. What could not be fetched, which series are not pinned, which periods
are missing. Write "None." only if there are none. Never fill a gap with an estimate. -->

- ...

## Sources

<!-- Every URL used above, each with an entry in notes/evidence/. -->

- ...
