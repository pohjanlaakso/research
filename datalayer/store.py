"""Where fetched payloads go, and the fetch log."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

from .registry import ROOT, Series

INCOMING = ROOT / "data" / "incoming"
FETCH_LOG_FIELDS = ("retrieved_at_utc", "series_id", "source", "url", "http_status", "bytes",
                    "sha256", "source_vintage", "vintage", "vintage_kind", "file", "n_obs",
                    "access", "note")


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    return sha256_bytes(p.read_bytes())


def known_hashes(series: Series, root: Path = ROOT) -> dict[str, Path]:
    """sha256 -> path for every payload of this series already in raw/ or incoming/."""
    out = {}
    for base in (root / "data" / "raw", root / "data" / "incoming"):
        d = base / series.source / series.id
        if d.exists():
            for p in d.iterdir():
                if p.is_file() and not p.name.endswith(".meta.json"):
                    out[sha256_file(p)] = p
    return out


def write_incoming(series: Series, content: bytes, ext: str, meta: dict,
                   root: Path = ROOT) -> Path:
    d = root / "data" / "incoming" / series.source / series.id
    d.mkdir(parents=True, exist_ok=True)
    stamp = meta["retrieved_at_utc"].replace(":", "").replace("-", "")
    path = d / f"{meta['vintage']}__{stamp}.{ext}"
    path.write_bytes(content)
    Path(str(path) + ".meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n",
                                              encoding="utf-8")
    return path


def append_fetch_log(row: dict, root: Path = ROOT) -> Path:
    log = root / "data" / "incoming" / "FETCH_LOG.csv"
    log.parent.mkdir(parents=True, exist_ok=True)
    new = not log.exists()
    with log.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FETCH_LOG_FIELDS)
        if new:
            w.writeheader()
        w.writerow({k: row.get(k, "") for k in FETCH_LOG_FIELDS})
    return log
