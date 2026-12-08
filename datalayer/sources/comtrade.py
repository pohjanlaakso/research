"""UN Comtrade API, JSON. Key: COMTRADE_API_KEY (header Ocp-Apim-Subscription-Key).

With a key: /data/v1/get/... . Without one: the public preview route, marked
access=preview in the fetch log. The preview route answered a multi-year request
with HTTP 400 "Maximum number of periods for preview is 1" (live-smoke run
47763869330), so a request for several periods needs the key and is SKIPPED
without it.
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
    several = "," in str(params.get("period", ""))
    return Request("GET", f"{BASE}public/v1/preview/{path}", params=params, key_env=KEY_ENV,
                   key_required=several)


def parse(content: bytes):
    rows = []
    for d in json.loads(content).get("data") or []:
        v = d.get("primaryValue")
        if v is None:
            continue
        row = {"period": str(d.get("period") or d.get("refYear")), "value": float(v)}
        row.update({k: d.get(k) for k in ("reporterCode", "partnerCode", "partner2Code", "flowCode", "cmdCode",
                                            "motCode", "customsCode", "classificationCode")
                    if k in d})
        rows.append(row)
    return rows


def source_vintage(content: bytes):
    return None
