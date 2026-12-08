# Zero-trust checks

Nothing a model writes is accepted because the model says so. Every figure is computed
again, every quote is looked up at its source, every cited claim is read against its
quote by a second model, and the assistant is re-tested on questions with known
answers. The results are counted, and the counts become a weekly rate.

| # | check | script | runs | blocks a merge? |
|---|---|---|---|---|
| 1 | recompute every figure in `results/results.json` and every logged number claim | `scripts/recompute.py` | `verify`, weekly | yes, on MISMATCH / NOT_REPRODUCED / UNREPRODUCIBLE |
| 2a | each saved quote is on its source page | `scripts/check_quotes.py` | `verify` (changed evidence files), weekly (all) | yes, on NOT_FOUND; UNREACHABLE is reported as unverified |
| 2b | a judge model checks that the quote supports the claim, and lists uncited external claims and misdescribed numbers | `scripts/support_check.py` | `verify` (changed notes), weekly (all) | yes, on any non-OK row |
| 3 | hallucination-rate report and chart | `scripts/hallucination_report.py` | weekly (`weekly-report` workflow opens a PR) | no |
| 4 | re-fetch every source and flag revisions to pinned series | `scripts/revision_report.py` | weekly (`revision-watch` workflow opens a PR when values changed) | no |
| 5 | known-answer regression, answered by the model with CLAUDE.md as its prompt | `scripts/regression_agent.py` | `verify` when CLAUDE.md, `.claude/`, `datalayer/`, `data/`, `claims/` or the regression scripts change; weekly | yes, on any wrong answer |

All steps live in the `verify` job of `.github/workflows/checks.yml`, the status check the
`protect-main` ruleset requires. Each step runs even when an earlier one failed, so the
job summary shows every result.

## What each check trusts

- **Recompute** trusts only `data/raw/` files whose sha256 matches `data/series.toml`
  (pinned vintage) or `data/raw/MANIFEST.sha256` (older vintages). It checks a result
  two ways: applying its named transform directly, and rerunning its `produced_by` script
  in a scratch copy with an empty `results.json` and no network. A `produced_by` script
  must therefore run with no arguments and write all of its results. A result whose
  vintage is no longer the pinned one is STALE (a warning) if it still recomputes from
  its own vintage.
- **Quote check** trusts the live source page. A page that cannot be read leaves the
  quote unverified, which is counted separately and never as passed.
- **Support check** uses a judge model in a fresh request that sees only the note, the
  saved quotes and `results.json`. The judge is checked mechanically too: a SUPPORTED
  verdict counts only if the words it cites are in the saved quote, and a finding counts
  only if its text is on the line it names. Its table has the verifier's format, so
  `scripts/log_claims.py --verifier-report` can log it.
- **Regression** gives the model four tools (list the registry, read a pinned series,
  arithmetic, submit). Expected answers are computed at scoring time from pinned data
  and never shown to it. `prompt_version` is a hash of CLAUDE.md, the runner and the
  question set, so the log shows when the prompt changed.
- **Hand audit** (`scripts/audit_sample.py`, monthly, Tatu) trusts nothing in the
  system. It samples claims that passed every automated check, so its miss rate is
  what the checks miss.

## Settings (repository Settings > Secrets and variables > Actions)

| name | kind | needed for | default |
|---|---|---|---|
| `ANTHROPIC_API_KEY` | secret | support check, regression | none: both report SKIPPED (a warning, not a pass) |
| `JUDGE_MODEL` | variable | support check | `claude-opus-5-5` |
| `REGRESSION_MODEL` | variable | regression | `claude-opus-5-5` |

Setting `JUDGE_MODEL` to a model other than the one that writes the notes makes the
second pass more independent. The weekly workflows open pull requests with
`GITHUB_TOKEN`; if the repository does not allow Actions to create pull requests
(Settings > Actions > General > Workflow permissions), they open an issue with a
compare link instead.

## Logs

| file | written by | rows |
|---|---|---|
| `claims/claims_log.csv` | `scripts/log_claims.py` (every research run) | one per claim |
| `claims/zero_trust_log.csv` | `hallucination_report.py record` (weekly) | one per check run: checked, failed, unverified |
| `claims/regression_log.csv` | `scripts/regression.py score`, `regression_agent.py` (weekly) | one per question |
| `claims/audits/<YYYY-MM>.csv` | `scripts/audit_sample.py` + hand verdicts | one per audited claim |
| `claims/reports/weekly/<date>.md/.png` | `hallucination_report.py render` (weekly) | the report and chart |
| `claims/revisions/<date>.md` | `revision-watch` workflow | the revision report |

The `verify` job does not write logs (a pull request check cannot commit). The weekly
workflows commit theirs on a branch and open a PR for review.
