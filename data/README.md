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
  mode).

## New vintage, from the browser

1. On a PR, add the label **`fetch-vintage`**. GitHub Actions fetches every series
   (with the API key secrets) into `data/incoming/` and commits it to the PR branch.
   Claude may add this label.
2. Review the fetched files and the fetch log in the PR.
3. Add the label **`promote-vintage`**. Actions runs
   `scripts/promote_incoming.py --all-latest --pin --verified`: the newest payload
   of each series moves to `raw/`, the manifest is rebuilt, and vintage, sha256
   and `verified = true` are pinned in `series.toml`. **Only a human adds this
   label**: it is the sign-off on the data.

Both workflows then rerun `research-checks` on the new commit, because commits
made by Actions do not start workflows on their own.

Add `promote-vintage` **before merging**: the label only runs on an open PR.
While the label is on the PR, `verify` fails ("promotion not pending"), so the PR
cannot be merged before the promote commit lands; the promote workflow removes the
label and re-runs `verify` on its commit. If a
fetch PR was merged unpromoted, open any small PR from main and add the label
there; it promotes what is waiting in `data/incoming/`.

If a series already has a promoted file for the same vintage date (for example it
was re-fetched the day it was promoted), promotion skips it and logs `skip <ID>`
when the bytes are identical. If the bytes differ it is a `CONFLICT`: nothing is
overwritten, the run fails and prints the `git rm` that drops the incoming payload.
Remove it on the PR branch and add the label again.

Locally the same is `python -m datalayer.fetch --all`, then
`python scripts/promote_incoming.py <file> --pin`.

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

## Licensed series (source `restricted`)

Their files never come here: not to `incoming/`, not to `raw/`. They live in the private
repo `pohjanlaakso/research-sources`, `data/series.toml` pins their path and sha256, and a
session downloads them into git-ignored `restricted/` with
`python -m datalayer.restricted <ID>`. No `fetch-vintage` or `promote-vintage` step
applies to them. See docs/data-layer.md.
