"""The append-only forecast log (forecasts/log.csv) and its checks.

One row per (run, model, target, target period). A run enters the log through a PR
merged to main before its target periods are published; CI (scripts/check_forecast_log.py)
fails any edit or deletion of existing rows.
"""
from __future__ import annotations

import csv
import math
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / "forecasts" / "log.csv"
COLUMNS = ["run_id", "created_utc", "commit", "model", "target", "target_series",
           "target_select", "origin_period", "target_period", "horizon", "point",
           "lo80", "hi80", "lo95", "hi95", "last", "mase_scale", "input_vintages",
           "produced_by"]
NUMERIC = ["point", "lo80", "hi80", "lo95", "hi95", "last", "mase_scale"]
VINTAGE_RE = re.compile(r"^([A-Z0-9_]+)@(\d{4}-\d{2}-\d{2})$")


def read_rows(path: Path = LOG) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        r = csv.DictReader(f)
        if r.fieldnames != COLUMNS:
            raise ValueError(f"{path}: header must be {COLUMNS}, got {r.fieldnames}")
        return list(r)


def read_text_rows(text: str) -> list[dict]:
    lines = text.splitlines()
    if not lines:
        return []
    return list(csv.DictReader(lines))


def append(rows: list[dict], path: Path = LOG) -> None:
    new = not path.exists() or path.stat().st_size == 0
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        if new:
            w.writeheader()
        for row in rows:
            w.writerow({k: row[k] for k in COLUMNS})


def vintages(cell: str) -> list[tuple[str, str]]:
    out = []
    for part in cell.split(";"):
        m = VINTAGE_RE.match(part.strip())
        if not m:
            raise ValueError(f"input_vintages entry {part!r} is not ID@YYYY-MM-DD")
        out.append((m.group(1), m.group(2)))
    return out


def row_errors(row: dict) -> list[str]:
    """Checks that need no data: numbers, ordering of bounds, horizon arithmetic."""
    errs = []
    try:
        vals = {k: float(row[k]) for k in NUMERIC}
    except (TypeError, ValueError):
        return ["non-numeric value in " + ", ".join(NUMERIC)]
    if not all(math.isfinite(v) for v in vals.values()):
        errs.append("non-finite value")
    if not (vals["lo95"] <= vals["lo80"] <= vals["point"] <= vals["hi80"] <= vals["hi95"]):
        errs.append("bounds not ordered lo95 <= lo80 <= point <= hi80 <= hi95")
    try:
        o, t = pd.Period(row["origin_period"], freq="Q"), pd.Period(row["target_period"], freq="Q")
        if (t - o).n != int(row["horizon"]) or int(row["horizon"]) < 1:
            errs.append("horizon is not target_period - origin_period (>= 1)")
    except (ValueError, KeyError) as e:
        errs.append(f"bad period or horizon: {e}")
    try:
        vintages(row["input_vintages"])
    except ValueError as e:
        errs.append(str(e))
    if not (ROOT / row["produced_by"]).exists():
        errs.append(f"produced_by {row['produced_by']} does not exist")
    return errs
