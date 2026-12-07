"""JSON-stat 2.0 dataset parser (Eurostat API and StatFin PxWeb json-stat2)."""
from __future__ import annotations

import json
from itertools import product


def time_dimension(ds: dict) -> str | None:
    """The dimension holding periods: role.time if declared, else one named "time"."""
    role = (ds.get("role") or {}).get("time")
    if role:
        return role[0]
    return "time" if "time" in ds["id"] else None


def parse(content: bytes) -> list[dict]:
    ds = json.loads(content)
    ids = ds["id"]
    labels = []
    for dim_id in ids:
        index = ds["dimension"][dim_id]["category"]["index"]
        if isinstance(index, list):
            codes = index
        else:
            codes = sorted(index, key=index.get)
        labels.append(codes)
    values = ds["value"]
    status = ds.get("status") or {}
    time_dim = time_dimension(ds)
    rows = []
    for flat, combo in enumerate(product(*labels)):
        v = values.get(str(flat)) if isinstance(values, dict) else values[flat]
        if v is None:
            continue
        dims = dict(zip(ids, combo))
        row = {"period": dims.pop(time_dim) if time_dim else None, "value": float(v)}
        s = status.get(str(flat)) if isinstance(status, dict) else (
            status[flat] if isinstance(status, list) and flat < len(status) else None)
        if s:
            row["status"] = s
        row.update(dims)
        rows.append(row)
    return rows


def updated(content: bytes) -> str | None:
    return json.loads(content).get("updated")
