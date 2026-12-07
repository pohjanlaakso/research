# data/

- `raw/`: immutable source files exactly as downloaded. Claude can read them but
  is denied writes (`Edit(/data/raw/**)` in `.claude/settings.json`), and
  `tests/test_raw_data_integrity.py` fails if any file differs from
  `raw/MANIFEST.sha256`.
- `incoming/`: where Claude saves new downloads, each with a fetch log line
  (source URL, retrieval date, series ID, vintage). A human reviews them and moves
  them into `raw/`, then runs `python scripts/update_raw_manifest.py`.
- `processed/`: outputs of code in this repo. Never hand-edited.
