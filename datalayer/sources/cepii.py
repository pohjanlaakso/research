"""CEPII databases (www.cepii.fr/DATA_DOWNLOAD/). No key.

CEPII publishes its databases as files (zip, csv, dta) linked from each database's page
(`/CEPII/en/bdd_modele/bdd_modele_item.asp?id=<n>`); there is no query API. Only files
small enough to store whole are registered (see docs/trade-monitor.md for the others).

request.url  the file to download. CEPII file names carry the version (e.g.
             trade_volume_v202507.zip), so a new CEPII release is a new URL: updating
             a series means changing its URL.

parse() reads every CSV in the file (a zip's CSV members, or the file itself), comma-
separated with a header row, into rows: `period` = the `year` (or BACI's `t`) column,
`value` = the first of VALUE_COLUMNS the file has (NaN if none), `member` = the CSV a
row came from, and every column kept as text under its own name, so analysis code can
use another column as the value.
The files carry no release date that the fetcher reads: the vintage is the retrieval
date, and the CEPII version (e.g. v202507) is in the URL kept in the .meta.json.
"""
from __future__ import annotations

import csv
import io
import zipfile

from . import Request

EXT = "zip"
VALUE_COLUMNS = ("trade_volume_base100", "v", "value")
PERIOD_COLUMNS = ("year", "t")


def build(series) -> Request:
    return Request("GET", series.request["url"])


def ext(content: bytes) -> str:
    return "zip" if content.startswith(b"PK") else "csv"


def _num(x: str):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def parse_csv(text: str, member: str = "") -> list[dict]:
    reader = csv.DictReader(io.StringIO(text))
    cols = reader.fieldnames or []
    pcol = next((c for c in PERIOD_COLUMNS if c in cols), None)
    vcol = next((c for c in VALUE_COLUMNS if c in cols), None)
    out = []
    for rec in reader:
        v = _num(rec.get(vcol)) if vcol else None
        row = {"period": rec.get(pcol) if pcol else None,
               "value": v if v is not None else float("nan"), "member": member}
        for c in cols:
            if c not in row:
                row[c] = rec[c]
        out.append(row)
    return out


def parse(content: bytes) -> list[dict]:
    if not content.startswith(b"PK"):
        return parse_csv(content.decode("utf-8-sig"))
    out = []
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        for name in sorted(z.namelist()):
            if name.lower().endswith(".csv"):
                out += parse_csv(z.read(name).decode("utf-8-sig"), member=name)
    return out


def source_vintage(content: bytes):
    return None  # no release date in the files; the vintage is the retrieval date
