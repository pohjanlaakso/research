"""SDMX-ML 2.1 data parser (generic and structure-specific), for APIs that ignore
a CSV Accept header. Namespaces are ignored; only element local names matter."""
from __future__ import annotations

import xml.etree.ElementTree as ET


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def is_data(content: bytes) -> bool:
    head = content[:4000].decode("utf-8", "replace")
    return "DataSet" in head or "GenericData" in head or "StructureSpecificData" in head


def parse(content: bytes) -> list[dict]:
    root = ET.fromstring(content)
    rows = []
    for series in (e for e in root.iter() if _local(e.tag) == "Series"):
        key = {k: v for k, v in series.attrib.items()}
        for child in series:
            name = _local(child.tag)
            if name in ("SeriesKey", "Attributes"):
                key.update({v.get("id"): v.get("value") for v in child if v.get("id")})
        for obs in (o for o in series if _local(o.tag) == "Obs"):
            attrs = dict(obs.attrib)
            period = attrs.pop("TIME_PERIOD", None)
            value = attrs.pop("OBS_VALUE", None)
            for c in obs:  # generic format
                n = _local(c.tag)
                if n == "ObsDimension":
                    period = c.get("value")
                elif n == "ObsValue":
                    value = c.get("value")
                elif n == "Attributes":
                    attrs.update({v.get("id"): v.get("value") for v in c if v.get("id")})
            if value in (None, "", "NaN"):
                continue
            rows.append({"period": period, "value": float(value), **key, **attrs})
    return rows
