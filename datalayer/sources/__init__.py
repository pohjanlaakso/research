"""One module per source. Each exposes:

    build(series)            -> Request    (what to send; no network)
    parse(content: bytes)    -> list[dict] (rows with at least "period" and "value")
    source_vintage(content)  -> str | None (YYYY-MM-DD "last updated" if the payload says)
    EXT                      file extension for the stored payload

Base URLs and request shapes were written without network access to the sources
(blocked from the cloud session that wrote them). They are checked by the
`live-smoke` workflow; a series stays `verified = false` until a human confirms it.
"""
from __future__ import annotations

import importlib
import os
from dataclasses import dataclass, field


@dataclass
class Request:
    method: str
    url: str
    params: dict = field(default_factory=dict)
    json: dict | None = None
    headers: dict = field(default_factory=dict)
    key_env: str | None = None      # env var holding an API key, if the source uses one
    key_required: bool = False      # True: refuse to send without the key


class MissingKey(Exception):
    pass


def module(source: str):
    return importlib.import_module(f"{__name__}.{source}")


def api_key(env: str | None) -> str | None:
    return os.environ.get(env) if env else None


def iso_date(text: str | None) -> str | None:
    """First YYYY-MM-DD in a timestamp string, or None."""
    if not text:
        return None
    import re
    m = re.search(r"\d{4}-\d{2}-\d{2}", str(text))
    return m.group(0) if m else None


def drop_empty(d: dict) -> dict:
    return {k: v for k, v in d.items() if v not in ("", None)}
