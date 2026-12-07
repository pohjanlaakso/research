"""SDMX-CSV parser (OECD and IMF SDMX REST APIs)."""
from __future__ import annotations

import csv
import io


def parse(content: bytes) -> list[dict]:
    text = content.decode("utf-8-sig")
    rows = []
    for r in csv.DictReader(io.StringIO(text)):
        v = r.get("OBS_VALUE", "")
        if v in ("", "NaN", None):
            continue
        row = {"period": r.get("TIME_PERIOD"), "value": float(v)}
        row.update({k: val for k, val in r.items() if k not in ("TIME_PERIOD", "OBS_VALUE")})
        rows.append(row)
    return rows
