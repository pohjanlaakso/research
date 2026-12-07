"""data/raw/ is immutable: every file must match data/raw/MANIFEST.sha256."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("manifest", ROOT / "scripts" / "update_raw_manifest.py")
manifest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(manifest)


def recorded() -> dict[str, str]:
    out = {}
    for line in manifest.MANIFEST.read_text(encoding="utf-8").splitlines():
        if line.strip():
            h, name = line.split(None, 1)
            out[name.strip()] = h
    return out


def test_raw_files_match_manifest():
    assert manifest.MANIFEST.exists(), "data/raw/MANIFEST.sha256 is missing"
    assert manifest.current() == recorded(), (
        "data/raw/ differs from MANIFEST.sha256. Raw data is read-only for Claude; "
        "a human promotes new files and runs scripts/update_raw_manifest.py."
    )
