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
    return frame(s, path, s.vintage, s.sha256, root)


def frame(s: Series, path: Path, vintage: str, sha256: str, root: Path = ROOT) -> pd.DataFrame:
    """Parse one stored payload of series `s` into the DataFrame load() returns.
    The caller has already checked the file's checksum."""
    rows = sources.module(s.source).parse(path.read_bytes())
    df = pd.DataFrame(rows)
    if df.empty:
        df = pd.DataFrame(columns=["period", "value"])
    df = df.dropna(subset=["period"]).sort_values("period").reset_index(drop=True)
    try:
        shown = path.relative_to(root).as_posix()
    except ValueError:
        shown = path.as_posix()
    df.attrs.update({"series_id": s.id, "vintage": vintage, "units": s.units,
                     "transform": s.transform, "source": s.source, "sha256": sha256,
                     "path": shown, "frequency": s.frequency})
    return df


def manifest(root: Path = ROOT) -> dict[str, str]:
    """data/raw/MANIFEST.sha256 as {path relative to data/raw: sha256}."""
    f = root / "data" / "raw" / "MANIFEST.sha256"
    out = {}
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                h, name = line.split(None, 1)
                out[name.strip()] = h
    return out


def load_vintage(series_id: str, vintage: str, *, root: Path = ROOT,
                 registry: Path | None = None) -> pd.DataFrame:
    """A promoted vintage of a series that may no longer be the pinned one.

    The pinned vintage is checked against data/series.toml (as load() does); an older
    vintage is checked against data/raw/MANIFEST.sha256, which the human promotion step
    writes. Raises NotPinned if that vintage was never promoted to data/raw/.
    """
    s = get(series_id, registry) if registry else get(series_id)
    if s.pinned and vintage == s.vintage:
        return load(series_id, root=root, registry=registry)
    if s.source == "restricted":   # only the pinned file is checked (no MANIFEST outside data/raw)
        raise NotPinned(f"{series_id}: only the pinned vintage {s.vintage} of a restricted series can be loaded")
    found = sorted(p for p in s.raw_dir(root).glob(f"{vintage}.*")
                   if not p.name.endswith(".meta.json"))
    if not found:
        raise NotPinned(f"{series_id}: vintage {vintage} is not in data/raw/")
    path = found[0]
    rel = path.relative_to(root / "data" / "raw").as_posix()
    want = manifest(root).get(rel)
    got = sha256_file(path)
    if want is None:
        raise RegistryError(f"{series_id}: {rel} is not listed in data/raw/MANIFEST.sha256")
    if got != want:
        raise RegistryError(f"{series_id}: {rel} has sha256 {got}, MANIFEST.sha256 says {want}")
    return frame(s, path, vintage, got, root)
