# claims/: hallucination bookkeeping

Counted, not guessed. Three records, all plain CSV under git:

| file | written by | what it records |
|---|---|---|
| `claims_log.csv` | `scripts/log_claims.py` at the end of every research run | every number, date and citation in `notes/`, with the claim linter's verdict and the verifier's verdict |
| `audits/<YYYY-MM>.csv` | `scripts/audit_sample.py`, then filled in by hand | a random sample of claims both checks passed, with a human verdict |
| `regression_log.csv` | `scripts/regression.py score` | answers to the known-answer question set, per model and prompt version |

`scripts/claims_report.py` turns them into rates by month (definitions in its docstring).
`scripts/hallucination_report.py` adds `zero_trust_log.csv` (counts from the recompute,
quote and support checks) and renders the weekly report and chart; the `weekly-report`
workflow runs it every Monday. See docs/zero-trust.md for all the automatic checks.

## Every research run

```
python tests/claim_linter.py notes/
# run the verifier subagent; save its table (failures + `Reviewed:` lines) to claims/verifier/<run_id>.md
python scripts/log_claims.py notes/ --model <model id> --run-id <run_id> \
    --verifier-report claims/verifier/<run_id>.md
```

Log the draft **before** fixing what the checks found, then fix, re-run the checks
and log again: the first run counts the failures, the second shows them fixed.
`tests/test_claims.py` fails if any note in `notes/` is not in the log in its
current version, so CI blocks a PR with an unlogged note.

## Monthly audit (about 20 claims)

```
python scripts/audit_sample.py --month 2026-12
# open claims/audits/2026-12.csv; for each row check the claim against the raw
# file or the source URL; fill hand_verdict (CORRECT / WRONG / UNSUPPORTED),
# source_checked, auditor, audit_comment
python scripts/claims_report.py --month 2026-12 --out claims/reports/2026-12.md
```

The sample is drawn only from claims that passed both automated checks, because
the audit exists to measure what those checks miss. The same month always draws
the same sample.

## Known-answer regression

After changing prompts, the model, or CLAUDE.md:

```
python scripts/regression.py questions        # give these to a fresh session
python scripts/regression.py score answers.json --model <id> --prompt-version <v>
```

Expected answers are computed at scoring time from the pinned data, never stored.
Questions whose series is not pinned yet are BLOCKED and not scored. Questions
with `expect = "unavailable"` pass only if the model answers UNAVAILABLE.
