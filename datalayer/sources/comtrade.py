"""UN Comtrade API, JSON. Key: COMTRADE_API_KEY (header Ocp-Apim-Subscription-Key).

With a key: /data/v1/get/... . Without one: the public preview route, which
returns a capped number of records, so a preview fetch is marked as such in the
fetch log and should not be promoted for series that may exceed the cap.
"""
import json

from . import Request, api_key, drop_empty

BASE = "https://comtradeapi.un.org/"
EXT = "json"
KEY_ENV = "COMTRADE_API_KEY"


def build(series) -> Request:
    r = series.request
    path = f"{r['type']}/{r['freq']}/{r['classification']}"
    params = drop_empty(dict(r.get("params", {})))
    key = api_key(KEY_ENV)
    if key:
        return Request("GET", f"{BASE}data/v1/get/{path}", params=params,
                       headers={"Ocp-Apim-Subscription-Key": key}, key_env=KEY_ENV)
    return Request("GET", f"{BASE}public/v1/preview/{path}", params=params, key_env=KEY_ENV)


def parse(content: bytes):
    rows = []
    for d in json.loads(content).get("data") or []:
        v = d.get("primaryValue")
        if v is None:
            continue
        row = {"period": str(d.get("period") or d.get("refYear")), "value": float(v)}
        row.update({k: d.get(k) for k in ("reporterCode", "partnerCode", "flowCode", "cmdCode")
                    if k in d})
        rows.append(row)
    return rows


def source_vintage(content: bytes):
    return None
