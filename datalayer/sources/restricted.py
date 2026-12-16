"""Licensed files kept in the private repository pohjanlaakso/research-sources.

The research repository is public, so a licensed series (such as Tatu's Macrobond export
of the Baltic Dry Index) never enters data/incoming/ or data/raw/ here. Its registry entry
pins the file's sha256 and vintage; `python -m datalayer.restricted <ID>` downloads the
file from the private repository through the GitHub API into data/restricted/<ID>/
(git-ignored) and checks it against the pin; datalayer.load() then reads it from there,
as it reads data/raw/ for other sources. `datalayer.fetch` skips these series.

request.repo  owner/name of the private repository (pohjanlaakso/research-sources)
request.path  the file in that repository, e.g. data/macrobond/BDI/2026-12-16.xlsx; a new
              delivery is a new file, so a new vintage is a new path and a new pin
request.ref   branch or commit to read (default main)

Read in Claude Code sessions only, never in this public repo's CI (Tatu's decision
2026-12-16 pending; see docs/data-layer.md). Token: RESEARCH_SOURCES_TOKEN, else GH_TOKEN /
GITHUB_TOKEN, else the signed-in gh CLI. No token, no data: the series is unavailable,
never substituted.

parse() reads a Macrobond spreadsheet export: on every sheet, a row whose first date cell
(an Excel date) is followed by a number is one observation, period "YYYY-MM-DD", value =
that number; the label row above the data (e.g. "World, Baltic Exchange, Shipping, Dry
Index (BDI), USD") and blank rows are skipped. It fails if it finds no observations or the
same date twice.
"""
from __future__ import annotations

import datetime as dt
import io

from . import Request

EXT = "xlsx"
API = "https://api.github.com/repos/{repo}/contents/{path}"
TOKEN_ENVS = ("RESEARCH_SOURCES_TOKEN", "GH_TOKEN", "GITHUB_TOKEN")


def build(series) -> Request:
    r = series.request
    return Request("GET", API.format(repo=r["repo"], path=r["path"]),
                   params={"ref": r.get("ref", "main")},
                   headers={"Accept": "application/vnd.github.raw"},
                   key_env="RESEARCH_SOURCES_TOKEN", key_required=True)


def _date(cell) -> str | None:
    if isinstance(cell, dt.datetime):
        return cell.date().isoformat()
    if isinstance(cell, dt.date):
        return cell.isoformat()
    return None


def parse(content: bytes) -> list[dict]:
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    out = []
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            cells = list(row)
            j = next((i for i, c in enumerate(cells) if _date(c)), None)
            if j is None or j + 1 >= len(cells):
                continue
            v = cells[j + 1]
            nums = [c for c in cells[j + 1:] if isinstance(c, (int, float)) and not isinstance(c, bool)]
            if len(nums) > 1:
                raise ValueError(f"row {cells[j]} has {len(nums)} values: one series per file")
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out.append({"period": _date(cells[j]), "value": float(v), "sheet": ws.title})
    if not out:
        raise ValueError("no dated observations found in the spreadsheet")
    seen = [r["period"] for r in out]
    dup = sorted({x for x in seen if seen.count(x) > 1})
    if dup:
        raise ValueError(f"duplicate dates (more than one data sheet?): {dup[:5]}")
    return out


def ext_of(series) -> str:
    """The stored file's extension: that of request.path (only spreadsheets are parsed)."""
    e = series.request["path"].rsplit(".", 1)[-1].lower()
    if e != "xlsx":
        raise ValueError(f"{series.id}: only .xlsx deliveries are read, got .{e}")
    return e


def source_vintage(content: bytes):
    return None  # the vintage is the delivery date in the file name, pinned in series.toml
