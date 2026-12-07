"""Eurostat dissemination API, JSON-stat 2.0. No key."""
from . import Request, iso_date, jsonstat

BASE = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
EXT = "json"


def build(series) -> Request:
    r = series.request
    params = {"format": "JSON", "lang": "EN", **r.get("filters", {})}
    return Request("GET", BASE + r["dataset"], params=params)


parse = jsonstat.parse


def source_vintage(content: bytes):
    return iso_date(jsonstat.updated(content))
