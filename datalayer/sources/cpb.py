"""CPB Netherlands Bureau for Economic Policy Analysis, World Trade Monitor. No key.

CPB publishes the monitor as a spreadsheet whose file name changes with every monthly
release, so a fetch follows links:
  1. GET request.page (the World Trade Monitor page);
  2. for each regex in request.hops, follow the first link on the current page that
     matches it (case-insensitive), e.g. the newest release page;
  3. follow the first link matching request.link_pattern (default: any .xls/.xlsx link)
     and store that spreadsheet.

request.page          landing page URL
request.hops          list of link regexes to follow before looking for the file
request.link_pattern  regex the spreadsheet href must match

parse() reads every sheet: in each, the row with the most month headers (e.g. 2024m01,
2024M01, 2024-01, or a date) is the header; every row below it with a text label and
numbers under those headers is a series. Rows carry `sheet`, `code` (CPB's series code,
e.g. tgz_w1_qnmi_sn = world trade volume, 2021=100, seasonally adjusted; pdmi = prices)
and `label` (the row's text cells); analysis code selects a series by `code`.
Numeric cells left of the first month (CPB's weights) are not read.
"""
from __future__ import annotations

import io
import re
from urllib.parse import urljoin

from . import Request

EXT = "xlsx"
DEFAULT_PAGE = "https://www.cpb.nl/en/worldtrademonitor"
CODE = re.compile(r"^[a-z]{3}_[a-z0-9]{2}_[a-z]{4}_[a-z]{2}$")  # e.g. tgz_w1_qnmi_sn
MONTH = re.compile(r"^\s*(\d{4})\s*[mM-]\s*(\d{1,2})\s*$")


def build(series) -> Request:
    return Request("GET", series.request.get("page", DEFAULT_PAGE))


def links(html: str, base: str, pattern: str = r"\.xlsx?(\?|$)") -> list[str]:
    hrefs = re.findall(r'href=["\']([^"\']+)["\']', html, re.I)
    rx = re.compile(pattern, re.I)
    out = []
    for h in hrefs:
        u = urljoin(base, h.replace("&amp;", "&"))
        if rx.search(u) and u not in out:
            out.append(u)
    return out


def follow(series, content: bytes, url: str, step: int) -> Request | None:
    """Next request after page number `step`, or None once `content` is the spreadsheet."""
    if content.startswith(b"PK"):
        return None
    html = content.decode("utf-8", "replace")
    hops = series.request.get("hops", [])
    pattern = hops[step] if step < len(hops) else series.request.get(
        "link_pattern", r"\.xlsx?(\?|$)")
    if step > len(hops):
        raise ValueError(f"expected a spreadsheet after {step} links, got a page")
    found = links(html, url, pattern)
    if not found:
        some = links(html, url, r"download|\.xls|\.csv|data|trade|monitor|wtm")[:25]
        raise ValueError(f"no link matching {pattern!r}; candidate links: {some}")
    return Request("GET", found[0])


def period(header) -> str | None:
    if header is None:
        return None
    if hasattr(header, "year") and hasattr(header, "month"):
        return f"{header.year:04d}-{header.month:02d}"
    m = MONTH.match(str(header))
    return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}" if m else None


def sheets(content: bytes) -> dict[str, list[tuple]]:
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    out = {}
    for ws in wb.worksheets:
        ws.reset_dimensions()  # the file's stored dimension (A1) would hide every row
        out[ws.title] = [tuple(r) for r in ws.iter_rows(values_only=True)]
    return out


def parse_rows(table: list[tuple], sheet: str = "") -> list[dict]:
    """Find the header row with the most month columns, then read every labelled row."""
    best, cols = None, {}
    for i, row in enumerate(table[:60]):
        found = {j: p for j, c in enumerate(row) if (p := period(c))}
        if len(found) > len(cols):
            best, cols = i, found
    if best is None:
        return []
    first = min(cols)
    out = []
    for row in table[best + 1:]:
        text = [str(c).strip() for c in row[:first] if isinstance(c, str) and c.strip()]
        code = next((t for t in text if CODE.match(t)), "")
        label = " | ".join(t for t in text if t != code)
        if not (label or code):
            continue
        for j, p in cols.items():
            v = row[j] if j < len(row) else None
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out.append({"period": p, "value": float(v), "sheet": sheet, "code": code,
                            "label": label})
    return out


def parse(content: bytes):
    if not content.startswith(b"PK"):
        return []  # not a spreadsheet (e.g. the landing page)
    return [r for name, table in sheets(content).items() for r in parse_rows(table, name)]


def source_vintage(content: bytes):
    # The workbook's "modified" property is not the release date (a live fetch in
    # 2026-12 showed 2024-07-15), so the retrieval date is the vintage.
    return None
