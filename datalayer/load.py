"""Load a pinned series from data/raw/. Never touches the network."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import sources
from .registry import ROOT, RegistryError, Series, get
from .store import sha256_file


class NotPinned(Exception):
    """The series has no promoted vintage in data/raw/: the data is unavailable."""


def raw_path(series: Series, root: Path = ROOT) -> Path:
    """data/raw/<source>/<id>/<vintage>.<ext>; ext is the source's default unless the
    payload was stored under another (e.g. .xml for SDMX-ML)."""
    d = series.raw_dir(root)
    found = sorted(p for p in d.glob(f"{series.vintage}.*") if not p.name.endswith(".meta.json"))
    if found:
        return found[0]
    return d / f"{series.vintage}.{sources.module(series.source).EXT}"


def load(series_id: str, *, root: Path = ROOT, registry: Path | None = None) -> pd.DataFrame:
    """Observations of a pinned series as a DataFrame (period, value, ...dimensions).

    Metadata (series_id, vintage, units, transform, source, sha256, path) is in df.attrs.
    Raises NotPinned if nothing is promoted, RegistryError if the file's checksum
    differs from the pinned one.
    """
    s = get(series_id, registry) if registry else get(series_id)
    if not s.pinned:
        raise NotPinned(f"{series_id}: no vintage pinned in data/series.toml; data unavailable. "
                        "Fetch it, have a human promote it, then pin vintage + sha256.")
    path = raw_path(s, root)
    if not path.exists():
        raise NotPinned(f"{series_id}: pinned file {path} is missing")
    got = sha256_file(path)
    if got != s.sha256:
        raise RegistryError(f"{series_id}: {path} has sha256 {got}, registry pins {s.sha256}")
    rows = sources.module(s.source).parse(path.read_bytes())
    df = pd.DataFrame(rows)
    if df.empty:
        df = pd.DataFrame(columns=["period", "value"])
    df = df.dropna(subset=["period"]).sort_values("period").reset_index(drop=True)
    df.attrs.update({"series_id": s.id, "vintage": s.vintage, "units": s.units,
                     "transform": s.transform, "source": s.source, "sha256": s.sha256,
                     "path": path.relative_to(root).as_posix(), "frequency": s.frequency})
    return df
