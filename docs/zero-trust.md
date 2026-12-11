# Zero-trust checks

Nothing a model writes is accepted because the model says so. Every figure is computed
again, every quote is looked up at its source, every cited claim is read against its
quote by a second model, and the assistant is re-tested on questions with known
answers. The results are counted, and the counts become a weekly rate.

| # | check | script | runs | blocks a merge? |
|---|---|---|---|---|
| 1 | recompute every figure in `results/results.json` and every logged number claim | `scripts/recompute.py` | `verify`, weekly | yes, on MISMATCH / NOT_REPRODUCED / UNREPRODUCIBLE |
| 2a | each saved quote is on its source page | `scripts/check_quotes.py` | `verify` (changed evidence files), weekly (all) | yes, on NOT_FOUND; UNREACHABLE is reported as unverified |
| 2b | a judge subagent checks that the quote supports the claim, and lists uncited external claims and misdescribed numbers | `scripts/support_check.py` | session before each PR; `verify` re-checks every note | yes, if a note's check is missing, stale or has a non-OK row |
| 3 | hallucination-rate report and chart | `scripts/hallucination_report.py` | weekly (`weekly-report` workflow opens a PR) | no |
| 4 | re-fetch every source and flag revisions to pinned series | `scripts/revision_report.py` | weekly (`revision-watch` workflow opens a PR when values changed) | no |
| 5 | known-answer regression, answered by a subagent from the pinned data | `scripts/known_answers.py` | session, when CLAUDE.md, agent prompts, questions, data layer or pinned data change; `verify` re-scores | yes, if the recorded run is missing, stale or has a wrong answer |
| 6 | independent code review of changed code (correctness, maths, leakage, CLAUDE.md rules, tests) by a `code-reviewer` subagent; findings must quote the code verbatim | `scripts/code_review.py` | session before each PR that changes code; `verify` | yes, if the review is missing, out of date for the code, or has an open blocker |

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
  Values must match to a relative 1e-9. The exception is a `kind="model"` result that
  carries its own `rtol` (`datalayer.record(..., rtol=...)`, at most 1e-3), for
  output of iterative optimisers whose last digits depend on the CPU. Its rerun is
  accepted within that tolerance, and the detail column says so. The forecast report
  uses 1e-3 for backtest metrics and fitted parameters
  (`forecasting/report.py`, `FIT_RTOL`).
- **Quote check** trusts the live source page. A page that cannot be read leaves the
  quote unverified, which is counted separately and never as passed.
- **Support check** and **known-answer check** need a model, and there is no API key
  (company policy). So they run in the Claude Code session that opens the PR, on
  Tatu's plan, as fresh subagents (`.claude/agents/support-judge.md`,
  `.claude/agents/known-answers.md`), and their raw replies are committed under
  `claims/attestations/`. Each is tied to a sha256 fingerprint of what it checked:
  for a note, the note, the quotes it cites, the results it uses and the judge
  instructions; for the known answers, CLAUDE.md, the answerer prompt, the questions,
  `datalayer/`, `data/series.toml` and `data/raw/MANIFEST.sha256`. CI does not trust the
  stored verdicts: it re-derives the support verdicts from the judge's raw reply (a
  SUPPORTED verdict counts only if the words it cites are in the saved quote, a finding
  only if its text is on the line it names) and re-scores the stored answers against
  values it computes from `data/raw/`. It fails `verify` when a check is missing, its
  fingerprint no longer matches, or it fails.
- **Code review** also runs in the session (`.claude/agents/code-reviewer.md`, read-only
  tools). Its record in `claims/review/<fingerprint>.json` is tied to the path and content
  of every changed code file plus the reviewer instructions, so any later code edit needs
  a new review. CI re-checks that each finding quotes code that is really in the file and
  fails while a blocker is open. A finding can be dismissed only with a written reason,
  which the report shows to the human reviewer. CI proves a review ran on this exact
  code, not that the review was thorough: Tatu's PR review remains the gate.
- **What this cannot rule out.** The session that wrote a note also starts its judge,
  so a session could in principle skip the subagent and write a reply itself. CI's
  mechanical checks catch a reply that cites words not in the quote, but not a judge
  that is too lenient. The answerer has shell access to the repo and is told not to
  read the files that compute expected answers; it is not prevented. Tatu's monthly hand
  audit is the check on both. A pull request from a bot (fetch-vintage, promote-vintage,
  revision-watch) changes the pinned data, so its known-answer check goes stale: a
  session must run it on that branch before the merge.
- **Hand audit** (`scripts/audit_sample.py`, monthly, Tatu) trusts nothing in the
  system. It samples claims that passed every automated check, so its miss rate is
  what the checks miss.

## Settings

No secrets or variables are needed. The weekly workflows open pull requests with
`GITHUB_TOKEN`; if the repository does not allow Actions to create pull requests
(Settings > Actions > General > Workflow permissions), they open an issue with a
compare link instead.

## Logs

| file | written by | rows |
|---|---|---|
| `claims/claims_log.csv` | `scripts/log_claims.py` (every research run) | one per claim |
| `claims/zero_trust_log.csv` | `hallucination_report.py record` (weekly) | one per check run: checked, failed, unverified |
| `claims/regression_log.csv` | `scripts/regression.py score`, `known_answers.py record` (session) | one per question |
| `claims/attestations/support.json` | `support_check.py record` (session) | one per note: fingerprint, judge model, raw reply |
| `claims/attestations/known_answers.json` | `known_answers.py record` (session) | fingerprint, model, answers |
| `claims/audits/<YYYY-MM>.csv` | `scripts/audit_sample.py` + hand verdicts | one per audited claim |
| `claims/reports/weekly/<date>.md/.png` | `hallucination_report.py render` (weekly) | the report and chart |
| `claims/revisions/<date>.md` | `revision-watch` workflow | the revision report |

The `verify` job does not write logs (a pull request check cannot commit). Sessions
commit theirs with the PR; the weekly workflows commit theirs on a branch and open a PR.
