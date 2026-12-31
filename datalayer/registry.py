"""Read and validate data/series.toml."""
from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "data" / "series.toml"
SOURCES = ("statfin", "eurostat", "oecd", "imf", "comtrade", "wto", "tulli", "cpb", "unido", "bis",
           "vero", "cepii", "nyfed", "ecb", "restricted")
FREQUENCIES = ("A", "Q", "M", "D")
REQUIRED = ("source", "description", "units", "transform", "frequency", "request",
            "vintage", "sha256", "verified")
ID_RE = re.compile(r"^[A-Z0-9_]+$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class RegistryError(Exception):
    pass


@dataclass(frozen=True)
class Series:
    id: str
    source: str
    description: str
    units: str
    transform: str
    frequency: str
    request: dict = field(hash=False)
    vintage: str
    sha256: str
    verified: bool

    @property
    def pinned(self) -> bool:
        return bool(self.vintage and self.sha256)

    def raw_dir(self, root: Path = ROOT) -> Path:
        if self.source == "restricted":   # licensed files: git-ignored, see datalayer/restricted.py
            return root / "data" / "restricted" / self.id
        return root / "data" / "raw" / self.source / self.id


def validate(sid: str, entry: dict) -> list[str]:
    probs = []
    if not ID_RE.match(sid):
        probs.append(f"{sid}: id must match {ID_RE.pattern}")
    missing = [k for k in REQUIRED if k not in entry]
    if missing:
        probs.append(f"{sid}: missing {', '.join(missing)}")
        return probs
    if entry["source"] not in SOURCES:
        probs.append(f"{sid}: unknown source {entry['source']!r}")
    if entry["frequency"] not in FREQUENCIES:
        probs.append(f"{sid}: frequency must be one of {FREQUENCIES}")
    if not isinstance(entry["request"], dict):
        probs.append(f"{sid}: request must be a table")
    v, h = entry["vintage"], entry["sha256"]
    if bool(v) != bool(h):
        probs.append(f"{sid}: vintage and sha256 must be pinned together")
    if v and not DATE_RE.match(v):
        probs.append(f"{sid}: vintage must be YYYY-MM-DD, got {v!r}")
    if h and not re.fullmatch(r"[0-9a-f]{64}", h):
        probs.append(f"{sid}: sha256 must be 64 hex chars")
    if not isinstance(entry["verified"], bool):
        probs.append(f"{sid}: verified must be true/false")
    return probs


def load_registry(path: Path = REGISTRY) -> dict[str, Series]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    entries = data.get("series", {})
    probs = [p for sid, e in entries.items() for p in validate(sid, e)]
    if probs:
        raise RegistryError(f"{path}:\n  " + "\n  ".join(probs))
    return {sid: Series(id=sid, **{k: e[k] for k in REQUIRED}) for sid, e in entries.items()}


def get(series_id: str, path: Path = REGISTRY) -> Series:
    reg = load_registry(path)
    if series_id not in reg:
        raise RegistryError(f"series {series_id!r} is not in {path}")
    return reg[series_id]
