# Rules
- Never state a number, date, or citation from memory. Every figure must come from
  executed code against data/ and be logged with series ID, vintage, units, transform.
- Every external claim needs a source URL + a verbatim quote saved in notes/evidence/.
- If data is unavailable or a source can't be fetched, say so. Never estimate silently.
- Distinguish in prose: observed data / model output / your interpretation.

# Checks (run before finishing)
- pytest tests/ -x
- python tests/claim_linter.py notes/   # every number in prose must match a computed artifact
- Then run the `verifier` subagent on the notes you changed.
- When reporting, paste the commands and their output. Never just say "checks pass".

# Where things go
- data/raw/ is read-only for Claude. New downloads go to data/incoming/ (see data/README.md).
- Computed figures go in results/results.json, one entry per figure:
  `{"results": {"<id>": {"value": <number>, "series_id": "...", "vintage": "YYYY-MM-DD",
  "units": "...", "transform": "...", "period": "...", "produced_by": "<path to script>"}}}`
  The script must exist and must be what wrote the value.
- Evidence files in notes/evidence/*.md, one block per source:
  `Source: <url>`, `Retrieved: YYYY-MM-DD`, then one or more `> verbatim quote` lines.
- Do not edit .claude/settings.json, .claude/hooks/, tests/ or the linter to get a
  check to pass. Those changes need Tatu's review in a PR.
