"""European Central Bank Data Portal, SDMX 2.1 REST, CSV. No key.

request.flow and request.key name the dataflow and the series key, e.g. flow "SPF",
key "Q.U2.RGDP.POINT.P9M+LT.Q.AVG". Rows carry every dimension of the CSV.

SPF (Survey of Professional Forecasters): for rolling horizons (FCT_HORIZON P9M, P12M)
TIME_PERIOD is the TARGET period of the forecast; for LT (longer term) it is the survey
round. The payload has no release date: the vintage is the retrieval date.
"""
from . import Request, sdmxcsv

BASE = "https://data-api.ecb.europa.eu/service/data/"
EXT = "csv"


def build(series) -> Request:
    r = series.request
    return Request("GET", f"{BASE}{r['flow']}/{r['key']}", params={"format": "csvdata"})


def parse(content: bytes) -> list[dict]:
    rows = sdmxcsv.parse(content)
    if not rows:
        raise ValueError("no observations in the ECB payload")
    return rows


def source_vintage(content: bytes):
    return None
