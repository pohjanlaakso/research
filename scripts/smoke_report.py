#!/usr/bin/env python3
"""Summarise what a live fetch run (python -m datalayer.fetch --all --dest DIR) got.

For discovery probes it lists identifiers worth pinning: StatFin folders, SDMX
dataflows and WTO indicators whose names mention trade. Used by the live-smoke
workflow; prints only identifiers and names, no observation values.
"""
import json
import re
import sys
from pathlib import Path

KEYWORDS = re.compile(r"trade|export|import|merchandise|balance of payments|services|IMTS|BOP",
                      re.I)


def sdmx_flows(text: str) -> list[str]:
    out = []
    for m in re.finditer(r"<(?:\w+:)?Dataflow\b([^>]*)>(.*?)</(?:\w+:)?Dataflow>", text, re.S):
        attrs = dict(re.findall(r'(\w+)="([^"]*)"', m.group(1)))
        name = re.search(r"<(?:\w+:)?Name[^>]*>(.*?)</", m.group(2), re.S)
        name = name.group(1).strip() if name else ""
        if KEYWORDS.search(name) or KEYWORDS.search(attrs.get("id", "")):
            out.append(f"{attrs.get('agencyID')},{attrs.get('id')},{attrs.get('version')}  {name}")
    return out


def main(root: str) -> int:
    files = sorted(p for p in Path(root).rglob("*") if p.is_file()
                   and not p.name.endswith(".meta.json") and p.name != "FETCH_LOG.csv")
    for p in files:
        raw = p.read_bytes()
        print(f"=== {p.relative_to(root)}  ({len(raw)} bytes)")
        text = raw.decode("utf-8", "replace")
        if text.lstrip().startswith("<"):
            dims = re.findall(r'<(?:\w+:)?(Dimension|TimeDimension)\b[^>]*\bid="([^"]+)"[^>]*?'
                              r'(?:position="(\d+)")?', text)
            if dims:
                print("  dimensions (in key order):",
                      ".".join(d[1] for d in dims if d[0] == "Dimension"),
                      "| time:", ",".join(d[1] for d in dims if d[0] == "TimeDimension"))
            flows = sdmx_flows(text)
            print(f"  {len(flows)} trade-related dataflow(s):")
            for f in flows[:200]:
                print("   ", f)
            continue
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            print("  " + text[:800].replace("\n", "\n  "))
            continue
        if isinstance(data, list):
            for d in data[:300]:
                if isinstance(d, dict):
                    ident = d.get("id") or d.get("code") or d.get("Code")
                    name = d.get("text") or d.get("name") or d.get("Name") or ""
                    if "statfin" in str(p) or KEYWORDS.search(str(name)):
                        print(f"    {ident}  {name}")
        elif isinstance(data, dict):
            print("  keys:", sorted(data)[:20])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
