#!/usr/bin/env python3
"""Check forecasts/log.csv (CI, `verify`).

    python scripts/check_forecast_log.py [--base origin/main] [--log <path>]

--log checks another log of the same format (default forecasts/log.csv), such as
round five's prospective log forecasts/competition/r5/log.csv.

  1. Header and every row are well formed: numbers finite, lo95 <= lo80 <= point <=
     hi80 <= hi95, horizon = target_period - origin_period, produced_by exists.
  2. Append-only: the log on the base branch is an exact prefix of this one.
  3. Every input vintage is in data/raw/ with a matching checksum (pinned in
     data/series.toml, or listed in data/raw/MANIFEST.sha256).
  4. origin_period is the last published quarter of the target in that input vintage,
     so every target period was unpublished when the forecast was made.
  5. Rows new in this PR use the currently pinned vintage of every input series.
Exit code: 0 ok, 1 any violation.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from forecasting import log  # noqa: E402

LOG_REL = "forecasts/log.csv"


def base_rows(base: str, log_rel: str = LOG_REL) -> list[dict]:
    r = subprocess.run(["git", "show", f"{base}:{log_rel}"], cwd=ROOT,
                       capture_output=True, text=True)
    return log.read_text_rows(r.stdout) if r.returncode == 0 else []


def data_errors(rows: list[dict], new_ids: set[int]) -> list[str]:
    from datalayer import get, load_vintage
    from features.pipeline import select

    errs, frames, last = [], {}, {}
    for i, row in enumerate(rows):
        try:
            vs = log.vintages(row["input_vintages"])
        except ValueError:
            continue  # reported by row_errors
        for sid, v in vs:
            if (sid, v) not in frames:
                try:
                    frames[(sid, v)] = load_vintage(sid, v)
                except Exception as e:  # NotPinned, RegistryError, KeyError
                    frames[(sid, v)] = e
            f = frames[(sid, v)]
            if isinstance(f, Exception):
                errs.append(f"row {i + 2}: input {sid}@{v} unavailable: {f}")
                continue
            if i in new_ids and get(sid).vintage != v:
                errs.append(f"row {i + 2}: new row uses {sid}@{v}, but the pinned vintage "
                            f"is {get(sid).vintage}")
        tv = [v for sid, v in vs if sid == row["target_series"]]
        if not tv:
            errs.append(f"row {i + 2}: target series {row['target_series']} not in inputs")
            continue
        key = (row["target_series"], tv[0], row["target_select"])
        if key not in last:
            f = frames.get((row["target_series"], tv[0]))
            if isinstance(f, Exception) or f is None:
                continue
            try:
                last[key] = str(select(f, json.loads(row["target_select"])).dropna().index[-1])
            except (KeyError, ValueError) as e:
                errs.append(f"row {i + 2}: target selection fails: {e}")
                continue
        if row["origin_period"] != last[key]:
            errs.append(f"row {i + 2}: origin {row['origin_period']} is not the last "
                        f"published quarter {last[key]} of {row['target_series']}@{tv[0]}")
    return errs


def check(base: str | None, log_rel: str = LOG_REL) -> list[str]:
    try:
        rows = log.read_rows() if log_rel == LOG_REL else log.read_rows(ROOT / log_rel)
    except ValueError as e:
        return [str(e)]
    errs = []
    for i, row in enumerate(rows):
        errs += [f"row {i + 2}: {e}" for e in log.row_errors(row)]
    n_base = 0
    if base:
        old = base_rows(base) if log_rel == LOG_REL else base_rows(base, log_rel)
        n_base = len(old)
        if rows[:n_base] != old:
            errs.append(f"{log_rel} is append-only: rows on {base} were edited, reordered or "
                        "deleted")
    errs += data_errors(rows, set(range(n_base, len(rows))) if base else set())
    return errs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base")
    ap.add_argument("--log", default=LOG_REL, help="log path relative to the repository root")
    args = ap.parse_args(argv)
    errs = check(args.base, args.log)
    for e in errs[:50]:
        print(f"FAIL {e}")
    print(f"check_forecast_log {args.log}: {len(log.read_rows(ROOT / args.log)) if (ROOT / args.log).exists() else 0} "
          f"rows, {len(errs)} problems")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
