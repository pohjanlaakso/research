# data/

- `series.toml`: the pinned registry. Every series used anywhere is listed here
  with its source request, units, transform, **pinned vintage** and **sha256**.
- `raw/`: immutable source files exactly as downloaded, at
  `raw/<source>/<SERIES_ID>/<vintage>.<ext>` plus a `.meta.json` fetch record.
  Claude can read them but is denied writes (`Edit(/data/raw/**)` in
  `.claude/settings.json`), and `tests/test_raw_data_integrity.py` fails if any
  file differs from `raw/MANIFEST.sha256`. This is the cache: analysis code reads
  only from here, through `datalayer.load()`, which also checks the pinned sha256.
- `incoming/`: where fetches land (`python -m datalayer.fetch ...`), each payload
  with a `.meta.json` sidecar and a line in `incoming/FETCH_LOG.csv` (URL with keys
  redacted, retrieval time, HTTP status, sha256, source-reported vintage, access
  mode). A human reviews them, then runs
  `python scripts/promote_incoming.py <file> --pin`, which moves the file into
  `raw/`, rebuilds the manifest and pins vintage + sha256 in `series.toml`.
- `processed/`: outputs of code in this repo. Never hand-edited.

## Vintage

`vintage` is the source's own "last updated" date when the payload carries one
(`vintage_kind = source`), otherwise the retrieval date (`vintage_kind = retrieved`).
A new vintage is a new file and a registry change in a PR; old vintages stay.

## If a fetch fails

`datalayer.fetch` reports `FAILED` with the reason (unreachable, HTTP status,
parse error) and exits 1. It never substitutes other data. `datalayer.load()`
raises `NotPinned` ("data unavailable") for a series with nothing promoted; say
so in the note rather than estimating.
