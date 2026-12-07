"""IMF SDMX API (api.imf.org), SDMX-CSV. Key optional: IMF_API_KEY if set.

Same request shape as oecd.py. The IMF moved to a new data portal; whether this
base URL and anonymous access work is checked by the live-smoke workflow.
"""
from . import Request, api_key, sdmxcsv, sdmxml

BASE = "https://api.imf.org/external/sdmx/2.1/"
EXT = "csv"
CSV = "application/vnd.sdmx.data+csv; charset=utf-8"
KEY_ENV = "IMF_API_KEY"


def build(series) -> Request:
    r = series.request
    headers = {}
    if api_key(KEY_ENV):
        headers["Ocp-Apim-Subscription-Key"] = api_key(KEY_ENV)
    if r.get("resource", "data") == "dataflow":
        return Request("GET", BASE + "dataflow/" + (r.get("flow") or "all"),
                       params=dict(r.get("params", {})),
                       headers={**headers, "Accept": "application/xml"}, key_env=KEY_ENV)
    url = f"{BASE}data/{r['flow']}/{r.get('key') or 'all'}"
    return Request("GET", url, params=dict(r.get("params", {})),
                   headers={**headers, "Accept": CSV}, key_env=KEY_ENV)


def parse(content: bytes):
    if content.lstrip().startswith(b"<"):
        # structure responses have no observations; data may come back as SDMX-ML
        return sdmxml.parse(content) if sdmxml.is_data(content) else []
    return sdmxcsv.parse(content)


def source_vintage(content: bytes):
    return None
