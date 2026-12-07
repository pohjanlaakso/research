# Rules
- Never state a number, date, or citation from memory. Every figure must come from
  executed code against data/ and be logged with series ID, vintage, units, transform.
- Every external claim needs a source URL + a verbatim quote saved in notes/evidence/.
- If data is unavailable or a source can't be fetched, say so. Never estimate silently.
- Distinguish in prose: observed data / model output / your interpretation.

# Checks (run before finishing)
- pytest tests/ -x
- python tests/claim_linter.py notes/   # every number in prose must match a computed artifact
