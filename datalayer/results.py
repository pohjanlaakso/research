"""Write computed figures to results/results.json in the schema the claim linter checks."""
from __future__ import annotations

import json
import math
from pathlib import Path

from .registry import ROOT, get

RESULTS = ROOT / "results" / "results.json"
KINDS = ("observed", "model")


def record(result_id: str, value: float, *, series_id: str | list[str], transform: str,
           period: str, produced_by: str, units: str | None = None, kind: str = "observed",
           path: Path = RESULTS, root: Path = ROOT, registry: Path | None = None) -> dict:
    """Add or replace one result. Metadata (vintage, units) comes from the registry.

    kind: "observed" for a published value or a mechanical transform of one (level,
    yoy_pct, diff); "model" for anything estimated, forecast or simulated.
    series_id may be a list for model output built from several series.
    """
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"value must be a finite number, got {value!r}")
    if not (root / produced_by.split("::")[0]).exists():
        raise FileNotFoundError(f"produced_by {produced_by!r} does not exist")
    ids = [series_id] if isinstance(series_id, str) else list(series_id)
    specs = [get(i, registry) if registry else get(i) for i in ids]
    unpinned = [s.id for s in specs if not s.pinned]
    if unpinned:
        raise ValueError(f"series not pinned (no promoted vintage): {unpinned}")
    entry = {
        "value": value,
        "series_id": "+".join(s.id for s in specs),
        "vintage": "+".join(s.vintage for s in specs),
        "units": units or " / ".join(dict.fromkeys(s.units for s in specs)),
        "transform": transform,
        "period": period,
        "produced_by": produced_by,
        "kind": kind,
    }
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"results": {}}
    data.setdefault("results", {})[result_id] = entry
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return entry
