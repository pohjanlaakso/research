"""Finnish Customs (Tulli) Uljas statistical database API. No key.

Base: https://uljas.tulli.fi/uljas/graph/api.aspx (GET). Query types (request.atype):
  stats  list of the statistics (cubes) and their `ifile` paths      (konv=json)
  dims   dimensions of one cube                                       (konv=json)
  class  classification codes of one dimension (request.class_name)   (konv=json)
  data   observations                                                 (konv=json-stat)

request.ifile       cube path, e.g. "/DATABASE/01 ULKOMAANKAUPPATILASTOT/02 SITC/ULJAS_SITC"
request.classifiers {dimension label: [codes] | "=ALL" | "=LAST 24"}; labels are as the
                    `dims` call names them in request.lang (default "en"). Several codes
                    are joined with a double quote, as the API expects. A total's code is
                    the empty string, so it is reached with "=ALL" or by listing "".
The server caps a request at 50,000 cells and a URL at about 2,048 bytes.
"""
from __future__ import annotations

import json
import re

from . import Request, iso_date, jsonstat

BASE = "https://uljas.tulli.fi/uljas/graph/api.aspx"
EXT = "json"
TIME_HINTS = ("time", "aika", "period", "kuukausi", "month", "vuosi", "year", "quarter")
PERIOD = re.compile(r"^\d{4}(\d{2}|[QM]\d{1,2}|-\d{2})?$")


def codes(ds: dict, dim: str) -> list:
    idx = ds["dimension"][dim].get("category", {}).get("index", [])
    return list(idx) if isinstance(idx, (list, dict)) else []


def selection(values) -> str:
    if isinstance(values, str):
        return values
    return '"'.join(str(v) for v in values)


def build(series) -> Request:
    r = series.request
    atype = r.get("atype", "data")
    params = {"lang": r.get("lang", "en"), "atype": atype,
              "konv": "json-stat" if atype == "data" else "json"}
    if r.get("ifile"):
        params["ifile"] = r["ifile"]
    if atype == "class" and r.get("class_name"):
        params["class"] = r["class_name"]
    if atype == "data":
        for dim, vals in r.get("classifiers", {}).items():
            params[dim] = selection(vals)
    return Request("GET", BASE, params=params)


def to_jsonstat2(data: dict) -> dict:
    """Uljas may answer in JSON-stat 1.x (a bundle {"<name>": dataset} or a dataset with
    dimension.id/size). Return a JSON-stat 2.0 shaped dataset for jsonstat.parse."""
    if "id" in data and "dimension" in data:
        ds = dict(data)
    else:
        if "dataset" in data and isinstance(data["dataset"], dict):
            ds = data["dataset"]
        else:
            bundles = [v for v in data.values() if isinstance(v, dict) and "dimension" in v]
            if not bundles:
                raise ValueError(f"no JSON-stat dataset in keys {sorted(data)[:10]}")
            ds = bundles[0]
        dim = ds["dimension"]
        ds = {**ds, "id": dim["id"], "size": dim["size"], "role": dim.get("role") or ds.get("role"),
              "dimension": {k: v for k, v in dim.items() if k not in ("id", "size", "role")}}
    for d in ds["id"]:  # a one-category dimension may carry only a label
        cat = ds["dimension"][d].setdefault("category", {})
        if "index" not in cat:
            cat["index"] = list((cat.get("label") or {"": ""}).keys())
    if not (ds.get("role") or {}).get("time"):
        guess = [d for d in ds["id"] if PERIOD.match(str(codes(ds, d)[0] if codes(ds, d) else ""))
                 and all(PERIOD.match(str(c)) for c in codes(ds, d))]
        guess += [d for d in ds["id"] if any(h in d.lower() for h in TIME_HINTS)
                  or any(h in str(ds["dimension"][d].get("label", "")).lower() for h in TIME_HINTS)]
        if guess:
            ds["role"] = {**(ds.get("role") or {}), "time": [guess[0]]}
    return ds


def parse(content: bytes):
    data = json.loads(content)
    if isinstance(data, list):  # stats / dims / class listing (discovery)
        return [{"period": None, "value": float("nan"), "item": d} for d in data]
    if isinstance(data, dict) and "value" not in data and not any(
            isinstance(v, dict) and "value" in v for v in data.values()):
        return []  # metadata (e.g. the dims answer {"dimension": [...]}), no observations
    ds = to_jsonstat2(data)
    return jsonstat.parse(json.dumps(ds).encode())


def source_vintage(content: bytes):
    data = json.loads(content)
    if not isinstance(data, dict):
        return None
    if "updated" in data:
        return iso_date(data["updated"])
    for v in data.values():
        if isinstance(v, dict) and "updated" in v:
            return iso_date(v["updated"])
    return None
