"""Data layer: pinned series registry, source fetchers, raw-data loader, results writer.

Flow:  data/series.toml  --fetch-->  data/incoming/  --human promote-->  data/raw/
       data/raw/ (pinned vintage + sha256)  --load()-->  analysis  --record()-->  results/results.json

Nothing here downloads during load(): numbers only ever come from files pinned in
data/raw/ whose checksum matches the registry.
"""
from .registry import Series, get, load_registry  # noqa: F401
from .load import load, load_vintage  # noqa: F401
from .results import record  # noqa: F401
