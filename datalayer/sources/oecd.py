"""OECD Data Explorer SDMX REST API, SDMX-CSV. No key.

request.resource = "data" | "dataflow"; request.flow = "<agency>,<dsd>@<df>,<version>";
request.key = SDMX dimension key ("." separated, empty parts = all);
request.params = extra query parameters (startPeriod, endPeriod, ...).
"""
from . import Request, sdmxcsv, sdmxml

BASE = "https://sdmx.oecd.org/public/rest/"
EXT = "csv"
CSV = "application/vnd.sdmx.data+csv; charset=utf-8"


def build(series) -> Request:
    r = series.request
    if r.get("resource", "data") == "dataflow":
        return Request("GET", BASE + "dataflow/" + (r.get("flow") or "all"),
                       params=dict(r.get("params", {})),
                       headers={"Accept": "application/xml"})
    url = f"{BASE}data/{r['flow']}/{r.get('key') or 'all'}"
    return Request("GET", url, params=dict(r.get("params", {})), headers={"Accept": CSV})


def parse(content: bytes):
    if content.lstrip().startswith(b"<"):
        # structure responses have no observations; data may come back as SDMX-ML
        return sdmxml.parse(content) if sdmxml.is_data(content) else []  # structure (dataflow) response: stored for discovery, no observations
    return sdmxcsv.parse(content)


def source_vintage(content: bytes):
    return None  # SDMX-CSV carries no preparation date; retrieval date is used
