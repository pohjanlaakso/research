"""WTO Timeseries API, JSON. Key: WTO_API_KEY (header Ocp-Apim-Subscription-Key), required.

request.endpoint = "data" | "indicators" | "reporters" | ...; request.params = query.
"""
import json

from . import Request, api_key, drop_empty

BASE = "https://api.wto.org/timeseries/v1/"
EXT = "json"
KEY_ENV = "WTO_API_KEY"


def build(series) -> Request:
    r = series.request
    params = drop_empty(dict(r.get("params", {})))
    if r.get("endpoint", "data") == "data":
        params.setdefault("fmt", "json")
        params.setdefault("mode", "codes")
    headers = {}
    if api_key(KEY_ENV):
        headers["Ocp-Apim-Subscription-Key"] = api_key(KEY_ENV)
    return Request("GET", BASE + r.get("endpoint", "data"), params=params, headers=headers,
                   key_env=KEY_ENV, key_required=True)


def parse(content: bytes):
    data = json.loads(content)
    if not isinstance(data, dict):
        return []  # metadata listings (indicators, reporters) have no observations
    rows = []
    for d in data.get("Dataset") or []:
        v = d.get("Value")
        if v is None:
            continue
        period = str(d.get("Year"))
        pc = d.get("PeriodCode")
        if pc and pc not in ("A", "Y"):
            period = f"{period}-{pc}"
        row = {"period": period, "value": float(v)}
        row.update({k: d.get(k) for k in ("IndicatorCode", "ReportingEconomyCode",
                                          "PartnerEconomyCode", "ProductOrSectorCode",
                                          "UnitCode", "Unit", "ValueFlagCode")
                    if k in d})
        rows.append(row)
    return rows


def source_vintage(content: bytes):
    return None
