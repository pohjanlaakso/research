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


def dimension_values(p: Path) -> None:
    """Distinct values of each dimension column in a data payload (codes only, no values)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from datalayer import sources
    source = p.relative_to(p.parents[2]).parts[0]
    try:
        rows = sources.module(source).parse(p.read_bytes())
    except Exception as e:  # noqa: BLE001
        print(f"  could not parse: {type(e).__name__}: {e}")
        return
    rows = [r for r in rows if r.get("period") is not None]
    print(f"  {len(rows)} observation(s)")
    if not rows:
        return
    for col in rows[0]:
        if col == "value":
            continue
        vals = sorted({str(r.get(col)) for r in rows})
        print(f"    {col} ({len(vals)}): {', '.join(vals[:25])}{' ...' if len(vals) > 25 else ''}")


def unido_probe(raw: bytes) -> None:
    """OpenAPI paths if the payload is an API description, else the start of the payload."""
    text = raw.decode("utf-8", "replace")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        links = sorted(set(re.findall(r'href=["\']([^"\']*(?:api|swagger|dataset|IIP|iip)[^"\']*)', text)))
        print("  links:", links[:60])
        body = re.sub(r"<script.*?</script>|<style.*?</style>", " ", text, flags=re.S)
        body = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body))
        for m in re.finditer(r"[^.]{0,200}(?:dataset|IIP|swagger|getData|monthly)[^.]{0,200}", body, re.I):
            print("    ...", m.group(0).strip()[:400])
        return
    if isinstance(data, dict) and "paths" in data:
        for path, ops in data["paths"].items():
            for method, op in ops.items():
                params = [q.get("name") for q in op.get("parameters", [])]
                body = json.dumps(op.get("requestBody", {}).get("content", {}))[:300]
                print(f"    {method.upper()} {path} params={params} body={body}")
        for name, schema in list(data.get("components", {}).get("schemas", {}).items())[:40]:
            print(f"    schema {name}: {sorted((schema.get('properties') or {}).keys())}")
        return
    if isinstance(data, dict) and "countries" in data:  # getDataset metadata
        for k in ("id", "name", "dat_ins", "production_year", "units", "location",
                  "in_local_currency"):
            print(f"    {k}: {data.get(k)}")
        per = data.get("periods") or []
        print(f"    periods ({len(per)}): {per[:6]} ... {per[-6:]}")
        for k in ("variables", "activities", "groups", "unitList"):
            items = data.get(k) or []
            shown = [f"{i.get('c')}={(i.get('lang') or {}).get('en')}"
                     + (f" base={i['base_year']}" if i.get("base_year") else "")
                     + (f" type={i['type']}" if i.get("type") else "")
                     if isinstance(i, dict) else str(i) for i in items]
            print(f"    {k} ({len(items)}): {'; '.join(shown[:80])}")
        cs = data["countries"]
        print(f"    countries ({len(cs)}): " + ", ".join(f"{c.get('c')}={c.get('iso3')}" for c in cs))
        return
    if isinstance(data, list) and data and isinstance(data[0], dict) and "graphData" in data[0]:
        for d in data:  # latest-trends series: code, name, span (no values)
            g = d.get("graphData") or []
            print(f"    {d.get('c')} {d.get('n')}: {len(g)} points "
                  f"{g[0].get('p') if g else ''}..{g[-1].get('p') if g else ''}")
        return
    if isinstance(data, list):  # area trees: every non-country node, and whether it has data
        def walk(nodes, depth=0):
            for n in nodes:
                if n.get("type") != "C":
                    print(f"    {'  ' * depth}{n.get('code')} {n.get('name')} type={n.get('type')} "
                          f"hasData={n.get('hasData')}")
                walk(n.get("children") or [], depth + 1)
        walk([d for d in data if isinstance(d, dict)])
        return
    print("  " + json.dumps(data)[:8000])


def spreadsheet(p: Path) -> None:
    """Sheet names, the month header found, and the row labels (no values)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from datalayer.sources import cpb
    try:
        books = cpb.sheets(p.read_bytes())
    except Exception as e:  # noqa: BLE001
        print(f"  could not open: {type(e).__name__}: {e}")
        return
    for name, table in books.items():
        rows = cpb.parse_rows(table, name)
        periods = sorted({r["period"] for r in rows})
        labels = list(dict.fromkeys(f'{r["code"]}  {r["label"]}' for r in rows))
        print(f"  sheet {name!r}: {len(table)} rows, {len(labels)} series, "
              f"periods {periods[0] if periods else ''}..{periods[-1] if periods else ''}")
        for lab in labels[:80]:
            print(f"    {lab}")
        if not rows:
            for r in table[:12]:
                print("    head:", [c for c in r[:8] if isinstance(c, str)])


def main(root: str) -> int:
    files = sorted(p for p in Path(root).rglob("*") if p.is_file()
                   and not p.name.endswith(".meta.json") and p.name != "FETCH_LOG.csv")
    for p in files:
        raw = p.read_bytes()
        print(f"=== {p.relative_to(root)}  ({len(raw)} bytes)")
        if p.suffix == ".xlsx":
            meta = Path(str(p) + ".meta.json")
            if meta.exists():
                print("  from:", json.loads(meta.read_text())["request"]["url"])
            spreadsheet(p)
            continue
        if p.parts[-3] == "unido" and "PROBE" in p.parent.name:
            unido_probe(raw)
            continue
        if p.parts[-3] == "unido":
            dimension_values(p)
            continue
        if p.parts[-3] == "tulli":
            dimension_values(p)
            if "PROBE" not in p.parent.name:
                continue
            print("  " + raw.decode("utf-8", "replace")[:12000].replace("\n", " "))
            continue
        if p.suffix in (".csv", ".xml") or (p.suffix == ".json" and (
                "PROBE" in p.parent.name or p.parts[-3] in ("wto", "comtrade"))):
            dimension_values(p)
        text = raw.decode("utf-8", "replace")
        if text.lstrip().startswith("<") and "DataSet" not in text[:4000]:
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
            continue
        if isinstance(data, list):
            for d in data[:300]:
                if isinstance(d, dict):
                    ident = d.get("id") or d.get("code") or d.get("Code")
                    name = d.get("text") or d.get("name") or d.get("Name") or ""
                    if "statfin" in str(p) or "PROBE" in str(p) or KEYWORDS.search(str(name)):
                        print(f"    {ident}  {name}")
        elif isinstance(data, dict) and "variables" in data:  # PxWeb table metadata
            print("  title:", data.get("title"))
            for v in data["variables"]:
                vals = list(zip(v.get("values", []), v.get("valueTexts", [])))
                shown = "; ".join(f"{c}={t}" for c, t in vals[:30])
                print(f"    {v.get('code')} ({v.get('text')}, {len(vals)}): {shown}"
                      f"{' ...' if len(vals) > 30 else ''}")
        elif isinstance(data, dict):
            print("  keys:", sorted(data)[:20])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
