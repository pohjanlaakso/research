"""Finnish Tax Administration (Verohallinto) statistics, PxWeb API v1, JSON-stat 2.0. No key.

Same PxWeb software and request shape as StatFin (see statfin.py), different host and
database: https://vero2.stat.fi/PXWeb/api/v1/fi/Vero/. Variable and value codes are
Finnish (the fi, en and sv roots list the same database; codes were read from the fi
metadata by a live-smoke probe, 2026-12-08).

request.path  = table path under the Vero database, e.g. "Arvonlisavero/alv_101.px";
                empty = list the database root.
request.query = PxWeb query list: [{code, selection: {filter, values}}].
request.mode  = "metadata" to GET the table's variables and value codes.

Unlike StatFin, a whole-table POST (empty query) was answered in full (alv_101, probe
2026-12-08); the registered series still select codes to keep payloads small.
The JSON-stat "updated" field is the vintage.
"""
from __future__ import annotations

from . import Request
from .statfin import parse, source_vintage  # noqa: F401  (same payload format)

BASE = "https://vero2.stat.fi/PXWeb/api/v1/fi/Vero/"
EXT = "json"


def build(series) -> Request:
    r = series.request
    if not r.get("path"):
        return Request("GET", BASE)
    if r.get("mode") == "metadata":
        return Request("GET", BASE + r["path"])
    body = {"query": r.get("query", []), "response": {"format": "json-stat2"}}
    return Request("POST", BASE + r["path"], json=body)
