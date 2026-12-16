## Code review f8d17ccde09b27fe (claude-opus-5-5, 2026-12-11T23:14:07Z)

Status: **OK**. Scope: 51 file(s).

CI_RUN2 wording backed by evidence; missing f prefix drops the INTERP label.

| id | severity | category | file:line | issue | counted | dismissed |
|---|---|---|---|---|---|---|
| F1 | major | correctness | forecasts/competition/r1_page.py:310 | Literal holding {tag('INTERP')} lacks the f prefix, so the page prints the placeholder text and the interpretation carries only the MODEL tag. | yes |  |
