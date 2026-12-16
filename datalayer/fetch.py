"""Fetch registered series into data/incoming/ (never data/raw/).

    python -m datalayer.fetch FI_GDP_CP_A [MORE_IDS ...]
    python -m datalayer.fetch --all [--source eurostat]
    python -m datalayer.fetch --all --dry-run          # print requests, no network
    python -m datalayer.fetch --all --dest DIR         # live check: write under DIR instead

Each fetch writes the payload plus a .meta.json sidecar and appends a line to
data/incoming/FETCH_LOG.csv. If the payload is byte-identical to one already in
data/raw/ or data/incoming/, nothing new is written ("unchanged").

Exit code: 0 all ok/unchanged/skipped, 1 any fetch failed. A source that can't be
reached is reported as FAILED with the reason: never fall back to anything else.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

from . import sources
from .registry import ROOT, Series, load_registry
from .store import append_fetch_log, known_hashes, sha256_bytes, write_incoming

USER_AGENT = "research-datalayer/1 (python-requests)"
TIMEOUT = 60
RETRIES = 3


def redact(url: str, params: dict) -> str:
    safe = {k: ("***" if "key" in k.lower() else v) for k, v in params.items()}
    return url + ("?" + urlencode(safe) if safe else "")


def send(req: sources.Request):
    import requests

    headers = {"User-Agent": USER_AGENT, **req.headers}
    last = None
    for attempt in range(RETRIES):
        try:
            resp = requests.request(req.method, req.url, params=req.params, json=req.json,
                                    headers=headers, timeout=TIMEOUT)
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < RETRIES - 1:
                time.sleep(2 ** attempt * 2)
                continue
            return resp
        except requests.RequestException as e:  # network, DNS, proxy, TLS
            last = e
            time.sleep(2 ** attempt * 2)
    raise ConnectionError(f"{type(last).__name__}: {last}")


def fetch_one(series: Series, *, dest_root: Path = ROOT, dry_run: bool = False,
              log: bool = True) -> dict:
    mod = sources.module(series.source)
    req = mod.build(series)
    shown = redact(req.url, req.params)
    out = {"series_id": series.id, "source": series.source, "url": shown}
    if dry_run:
        return {**out, "status": "DRY-RUN", "detail": f"{req.method} {shown}"}
    if series.source == "restricted":  # licensed: never into data/incoming/ of this public repo
        return {**out, "status": "SKIPPED", "detail": "restricted: use python -m datalayer.restricted"}
    if req.key_required and not sources.api_key(req.key_env):
        return {**out, "status": "SKIPPED", "detail": f"needs API key in ${req.key_env}"}

    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    try:
        resp = send(req)
    except ConnectionError as e:
        return {**out, "status": "FAILED", "detail": f"unreachable: {e}"}
    if resp.status_code != 200:
        return {**out, "status": "FAILED", "http_status": resp.status_code,
                "detail": f"HTTP {resp.status_code}: {resp.text[:300]!r}"}
    step = 0
    while hasattr(mod, "follow"):  # multi-step sources: a landing page names the file (CPB)
        try:
            nxt = mod.follow(series, resp.content, resp.url, step)
        except Exception as e:  # noqa: BLE001 - report the reason verbatim
            return {**out, "status": "FAILED", "http_status": 200,
                    "detail": f"page {resp.url} fetched, next link not found: {e}"}
        if nxt is None:
            break
        step += 1
        shown = redact(nxt.url, nxt.params)
        out["url"] = shown
        try:
            resp = send(nxt)
        except ConnectionError as e:
            return {**out, "status": "FAILED", "detail": f"unreachable: {e}"}
        if resp.status_code != 200:
            return {**out, "status": "FAILED", "http_status": resp.status_code,
                    "detail": f"HTTP {resp.status_code}: {resp.text[:300]!r}"}

    content = resp.content
    digest = sha256_bytes(content)
    try:
        rows = mod.parse(content)
        src_vintage = mod.source_vintage(content)
    except Exception as e:  # noqa: BLE001 - report any parse failure verbatim
        return {**out, "status": "FAILED", "http_status": 200,
                "detail": f"downloaded but could not parse: {type(e).__name__}: {e}"}
    vintage = src_vintage or now.date().isoformat()
    if sources.api_key(req.key_env):
        access = "key"
    else:
        access = "preview" if series.source == "comtrade" else "anonymous"
    n_obs = sum(1 for r in rows if r.get("period") is not None)
    periods = sorted(str(r["period"]) for r in rows if r.get("period") is not None)
    summary = {**out, "http_status": 200, "bytes": len(content), "sha256": digest,
               "source_vintage": src_vintage or "", "vintage": vintage,
               "vintage_kind": "source" if src_vintage else "retrieved", "n_obs": n_obs,
               "periods": f"{periods[0]}..{periods[-1]}" if periods else "", "access": access}

    existing = known_hashes(series, dest_root)
    if digest in existing:
        return {**summary, "status": "UNCHANGED", "detail": f"same bytes as {existing[digest]}"}

    meta = {"series_id": series.id, "source": series.source, "description": series.description,
            "units": series.units, "transform": series.transform, "frequency": series.frequency,
            "request": {"method": req.method, "url": shown, "json": req.json},
            "retrieved_at_utc": now.isoformat().replace("+00:00", "Z"),
            **{k: summary[k] for k in ("http_status", "bytes", "sha256", "source_vintage",
                                       "vintage", "vintage_kind", "n_obs", "access")}}
    if hasattr(mod, "ext"):  # sources serving more than one format (BIS: CSV and xlsx)
        ext = mod.ext(content)
    else:
        ext = "xml" if content.lstrip()[:1] == b"<" and mod.EXT != "xlsx" else mod.EXT  # SDMX structure responses
    path = write_incoming(series, content, ext, meta, dest_root)
    if log:
        append_fetch_log({**meta, "url": shown, "file": path.relative_to(dest_root).as_posix(),
                          "note": "" if series.verified else "series not verified"}, dest_root)
    return {**summary, "status": "OK", "detail": f"wrote {path}"}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--source")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--dest", type=Path, default=ROOT,
                    help="repo root to write data/incoming/ under (default: this repo)")
    args = ap.parse_args(argv)

    reg = load_registry()
    ids = list(reg) if args.all else args.ids
    unknown = [i for i in ids if i not in reg]
    if unknown or not ids:
        print(f"unknown or no series: {unknown or '(none given)'}", file=sys.stderr)
        return 2
    chosen = [reg[i] for i in ids if not args.source or reg[i].source == args.source]

    failed = 0
    for s in chosen:
        r = fetch_one(s, dest_root=args.dest, dry_run=args.dry_run)
        failed += r["status"] == "FAILED"
        extra = "  ".join(f"{k}={r[k]}" for k in ("http_status", "bytes", "n_obs", "periods",
                                                   "vintage", "vintage_kind", "access")
                          if r.get(k) not in (None, ""))
        print(f"{r['status']:<9} {s.id:<28} {s.source:<9} {extra}")
        print(f"          {r.get('detail', '')}")
    print(f"fetch: {len(chosen)} series, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
