"""UNIDO Statistics Data Portal API (stat.unido.org/portal). No key.

Endpoints (from UNIDO's API guide and a public client of it; checked by live-smoke):
  GET  portal/dataset/getDataset/<datasetId>      metadata: countries, periods, variables
  POST portal/dataset/getData                     observations, datasets with activities (ISIC)
  POST portal/dataset/getDataWithoutActivities    observations, datasets without activities

request.path    path under https://stat.unido.org/
request.method  "GET" (default) or "POST"
request.body    JSON body for POST (datasetId, countryCode, variableCodes, periods, ...)
"""
from __future__ import annotations

import json

from . import Request, iso_date

BASE = "https://stat.unido.org/"
EXT = "json"
PERIOD_KEYS = ("period", "periodName", "year", "timePeriod", "time")
VALUE_KEYS = ("value", "obsValue", "dataValue", "val")


def build(series) -> Request:
    r = series.request
    method = r.get("method", "GET").upper()
    headers = {"Accept": "application/json"}
    if method == "POST":
        headers["Content-Type"] = "application/json"
    return Request(method, BASE + r["path"].lstrip("/"), params=dict(r.get("params", {})),
                   json=r.get("body") if method == "POST" else None, headers=headers)


def records(data):
    """Every dict in the payload that carries a period and a value."""
    if isinstance(data, list):
        for d in data:
            yield from records(d)
    elif isinstance(data, dict):
        if any(k in data for k in PERIOD_KEYS) and any(k in data for k in VALUE_KEYS):
            yield data
        else:
            for v in data.values():
                if isinstance(v, (list, dict)):
                    yield from records(v)


def parse(content: bytes):
    if not content.lstrip().startswith((b"{", b"[")):
        return []  # HTML (e.g. the Swagger page) from a discovery probe
    rows = []
    for d in records(json.loads(content)):
        p = next(d[k] for k in PERIOD_KEYS if k in d)
        v = next(d[k] for k in VALUE_KEYS if k in d)
        try:
            v = float(v)
        except (TypeError, ValueError):
            continue
        row = {"period": str(p), "value": v}
        row.update({k: x for k, x in d.items() if k not in PERIOD_KEYS + VALUE_KEYS
                    and isinstance(x, (str, int, float)) and not isinstance(x, bool)})
        rows.append(row)
    return rows


def source_vintage(content: bytes):
    if not content.lstrip().startswith(b"{"):
        return None
    data = json.loads(content)
    for k in ("dat_ins", "lastUpdate", "updated", "dateUpdated"):
        if isinstance(data, dict) and data.get(k):
            return iso_date(data[k])
    return None
