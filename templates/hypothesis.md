+++
id = "{id}"
title = "{title}"
registered = "{created}"
status = "registered"        # registered | tested | withdrawn (amendments go below)

# ---- frozen at registration: CI fails any later change without an amendment ----
statement = ""               # one falsifiable sentence
prediction = ""              # sign / size / ranking the hypothesis implies
series = []                  # IDs pinned in data/series.toml, e.g. ["FI_QNA_EXP_Q"]
sample = ""                  # periods, fixed before the test runs, e.g. "1995Q1-2025Q4"
transforms = ""              # e.g. "log diff of published SA volume"
test = ""                    # e.g. "OLS with HAC SE", "Granger", "Diebold-Mariano"
decision_rule = ""           # e.g. "reject H0 if Holm-adjusted p < alpha"
alpha = 0.05
family = "{family}"          # hypotheses tested together; p-values Holm-adjusted per family
# ---------------------------------------------------------------------------------

alternatives_considered = "" # what else would explain the same pattern

# Amendments (append only). Changing a frozen field needs a new entry in the same PR:
# [[amendments]]
# date = "YYYY-MM-DD"
# fields = ["sample"]
# reason = "why the change, decided before seeing the result"
+++

# {id}: {title}

## Rationale

<!-- Why this hypothesis, what literature or observation motivates it. No numbers
here unless they come from results/results.json; URLs need notes/evidence/ blocks. -->

## Data needed

<!-- Series already pinned, and any that must go through fetch-vintage / promote-vintage
first. An unpinned series blocks the test: no substitutes. -->
