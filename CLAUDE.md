# Rules
- Never state a number, date, or citation from memory. Every figure must come from
  executed code against data/ and be logged with series ID, vintage, units, transform.
- Every external claim needs a source URL + a verbatim quote saved in notes/evidence/.
- If data is unavailable or a source can't be fetched, say so. Never estimate silently.
- Distinguish in prose: observed data / model output / your interpretation.
  Label each statement `[OBS]`, `[MODEL]` or `[INTERP]`; start notes with
  `python scripts/new_note.py "<title>"` (template: templates/note.md). The claim
  linter fails unlabelled claims and `[OBS]` numbers that are model output.

# Checks (run before finishing)
- pytest tests/ -x
- python tests/claim_linter.py notes/   # every number in prose must match a computed artifact
- python scripts/recompute.py   # every figure in results.json recomputes from data/raw/
- Support check, for each note you changed (no API key: a fresh subagent is the judge):
  `python scripts/support_check.py prepare <note> --out /tmp/<name>.judge.md`, run the
  `support-judge` subagent on that file, save its JSON reply to a file, then
  `python scripts/support_check.py record <note> --judge <reply.json> --judge-model <model id>`.
  Fix what fails and repeat. Commit claims/attestations/support.json.
- Known-answer check, whenever CLAUDE.md, .claude/agents/, claims/regression/, datalayer/,
  data/series.toml or data/raw/ change (a new data vintage included):
  `python scripts/known_answers.py prompt --out /tmp/known_answers.md`, run the
  `known-answers` subagent on it, save its JSON reply, then
  `python scripts/known_answers.py record <reply.json> --model <model id>`.
  Commit claims/attestations/known_answers.json and claims/regression_log.csv.
- `python scripts/support_check.py verify` and `python scripts/known_answers.py verify`
  must pass before you open a PR. CI runs them and fails `verify` if a check is missing,
  out of date or failing (docs/zero-trust.md).
- Code review, whenever the branch changes code (*.py, workflows, agents, specs; see
  scripts/code_review.py): `python scripts/code_review.py prepare --out /tmp/review.md`,
  run the `code-reviewer` subagent on it, save its JSON reply, then
  `python scripts/code_review.py record <reply.json> --request /tmp/review.md --model <model id>`. Fix blockers and
  repeat (any code edit needs a new review). Dismiss a finding only with
  `--dismiss <id> "<reason>"` when it is wrong; tell Tatu in the PR. Commit claims/review/.
  `python scripts/code_review.py verify` must pass; CI runs it.
- Then run the `verifier` subagent on the notes you changed, and save its table to
  `claims/verifier/<run_id>.md`.
- `python scripts/log_claims.py notes/ --model <model id> --run-id <run_id> --verifier-report claims/verifier/<run_id>.md`
  Log the draft as checked, before fixing; after fixing, check and log again
  (see claims/README.md). CI fails if a note's current version is not logged.
- When reporting, paste the commands and their output. Never just say "checks pass".

# Where things go
- data/raw/ is read-only for Claude. New downloads go to data/incoming/ (see data/README.md).
  Claude may add the `fetch-vintage` PR label; never the `promote-vintage` label,
  which is the human sign-off that moves data into data/raw/.
- Series are pinned in data/series.toml. Fetch with `python -m datalayer.fetch <ID>`;
  read data only with `datalayer.load("<ID>")`; write figures with `datalayer.record(...)`.
  A series with no pinned vintage is unavailable: say so, don't substitute.
- Licensed data (source `restricted`, e.g. the Macrobond Baltic Dry Index): the file goes to
  the private repo pohjanlaakso/research-sources by PR (Tatu's merge is the sign-off), and
  data/series.toml pins its path and sha256. Read it in sessions only with
  `python -m datalayer.restricted <ID>` then `datalayer.load`; never copy its values into
  this public repo, notes, logs or PR text (docs/data-layer.md). Decided by Tatu 2026-12-16.
- Computed figures go in results/results.json, one entry per figure:
  `{"results": {"<id>": {"value": <number>, "series_id": "...", "vintage": "YYYY-MM-DD",
  "units": "...", "transform": "...", "period": "...", "produced_by": "<path to script>"}}}`
  The script must exist and must be what wrote the value.
- Evidence files in notes/evidence/*.md, one block per source:
  `Source: <url>`, `Retrieved: YYYY-MM-DD`, then one or more `> verbatim quote` lines.
- Do not edit .claude/settings.json, .claude/hooks/, tests/ or the linter to get a
  check to pass. Those changes need Tatu's review in a PR.

# Efficiency
- Be terse in chat; put prose in deliverable files; show diffs, not full files.
- Run pytest quietly (`pytest tests/ -x -q`). Keep tool output short.
- Don't spawn subagents unless I ask. Exception: the subagents listed under Checks
  (support-judge, known-answers, verifier, code-reviewer) are always required; never skip them.
- Don't re-read files already summarized in docs/. When a task is done, remind me to start a new thread.
