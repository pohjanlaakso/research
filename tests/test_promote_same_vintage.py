"""promote_incoming: same-date re-fetch is skipped if identical, a loud conflict if not."""
import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent


def _load(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("promote_sv", ROOT / "scripts/promote_incoming.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    raw = tmp_path / "data/raw/eurostat/A"
    monkeypatch.setattr(mod, "get", lambda sid: SimpleNamespace(id=sid, raw_dir=lambda root: raw))
    monkeypatch.setattr(mod, "pin", lambda *a, **k: (_ for _ in ()).throw(AssertionError("pinned")))
    return mod, raw


def _incoming(tmp_path, body: bytes) -> Path:
    d = tmp_path / "data/incoming/eurostat/A"
    d.mkdir(parents=True)
    src = d / "2026-12-08__20260108T120000Z.json"
    src.write_bytes(body)
    meta = {"series_id": "A", "vintage": "2026-12-08", "sha256": hashlib.sha256(body).hexdigest()}
    Path(str(src) + ".meta.json").write_text(json.dumps(meta))
    return src


def _promoted(raw: Path, body: bytes) -> Path:
    raw.mkdir(parents=True)
    dest = raw / "2026-12-08.json"
    dest.write_bytes(body)
    return dest


def test_identical_bytes_already_promoted_is_skipped(tmp_path, monkeypatch, capsys):
    mod, raw = _load(tmp_path, monkeypatch)
    dest = _promoted(raw, b'{"v": 1}')
    src = _incoming(tmp_path, b'{"v": 1}')
    assert mod.promote(src, do_pin=True, verified=True) == 0
    assert "skip A" in capsys.readouterr().out
    assert dest.read_bytes() == b'{"v": 1}' and src.exists()


def test_different_bytes_is_a_loud_conflict_and_never_overwrites(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    mod, raw = _load(tmp_path, monkeypatch)
    dest = _promoted(raw, b'{"v": 1}')
    src = _incoming(tmp_path, b'{"v": 2}')
    assert mod.promote(src, do_pin=True, verified=True) == 1
    out = capsys.readouterr()
    assert "CONFLICT A" in out.err and "git rm" in out.err
    assert out.out.startswith("::error")
    assert dest.read_bytes() == b'{"v": 1}' and src.exists()
