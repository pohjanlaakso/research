"""Statistics Finland PxWeb API (v1), JSON-stat 2.0. No key.

request.path  = table path under the StatFin database, e.g. "<folder>/<table>.px";
                empty = list the database root (discovery probe).
request.query = PxWeb query list: [{code, selection: {filter, values}}].
"""
import json

from . import Request, iso_date, jsonstat

BASE = "https://pxdata.stat.fi/PxWeb/api/v1/en/StatFin/"
EXT = "json"


def build(series) -> Request:
    r = series.request
    if not r.get("path"):
        return Request("GET", BASE)
    body = {"query": r.get("query", []), "response": {"format": "json-stat2"}}
    return Request("POST", BASE + r["path"], json=body)


def parse(content: bytes):
    data = json.loads(content)
    if isinstance(data, list):  # folder listing from a discovery probe
        return [{"period": None, "value": float("nan"), "id": d.get("id"), "text": d.get("text")}
                for d in data]
    return jsonstat.parse(content)


def source_vintage(content: bytes):
    data = json.loads(content)
    return iso_date(data.get("updated")) if isinstance(data, dict) else None
