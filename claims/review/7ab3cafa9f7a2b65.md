## Code review 7ab3cafa9f7a2b65 (claude-opus-5-5, 2026-12-11T14:41:16Z)

Status: **OK**. Scope: 50 file(s).

No blocker. Core maths and leakage handling consistent with settings and references. Minor: rolling C3 indirect pre-window dependence, direct registry read, missing equivariance tests, loose check-sum tolerance, hard-coded page threshold.

| id | severity | category | file:line | issue | counted | dismissed |
|---|---|---|---|---|---|---|
| F1 | minor | leakage | forecasting/competition/backtest.py:72 | In the rolling window, C3 trains on B2 errors from origins inside the window, but those B2 paths were fitted on windows reaching back before the current start; indirect dependence on pre-window data (not look-ahead). Flag for a decision. | yes |  |
| F2 | minor | other | forecasting/competition/data.py:61 | Release-lag measurement parses data/series.toml directly instead of the datalayer registry. | yes |  |
| F3 | minor | tests | tests/test_competition_maths.py:1 | No scale/units-equivariance tests for BENCH, B1-B3, C3, E1; no Monte Carlo size check for DM-HLN. | yes |  |
| F4 | minor | correctness | forecasting/competition/report.py:109 | Check sums recorded with rtol 1e-3 while hyptest.check_csv uses 1e-10. | yes |  |
| F5 | minor | other | forecasts/competition/r1_page.py:221 | 'B3 has the largest errors in most groups' gated on hard-coded 6, not n_groups/2; `(rat(...) or 9)` treats 0 as missing. | yes |  |
