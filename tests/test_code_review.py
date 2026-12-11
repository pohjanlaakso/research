"""Tests for scripts/code_review.py on a throwaway git repository."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import code_review as cr  # noqa: E402


def sh(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    sh(r, "init", "-q", "-b", "main")
    sh(r, "config", "user.email", "t@example.com")
    sh(r, "config", "user.name", "t")
    (r / "m.py").write_text("def f(x):\n    return x + 1\n")
    (r / "notes.md").write_text("prose\n")
    sh(r, "add", ".")
    sh(r, "commit", "-qm", "base")
    sh(r, "checkout", "-qb", "feature")
    (r / "m.py").write_text("def f(x):\n    return x - 1\n")
    (r / "data").mkdir()
    (r / "data" / "x.py").write_text("ignored = 1\n")
    (r / "notes.md").write_text("changed prose\n")
    agent = tmp_path / "agent.md"
    agent.write_text("instructions v1\n")
    return r, agent


def reply(findings=(), files=("m.py",)):
    return {"files_reviewed": list(files), "findings": list(findings), "summary": "s"}


BLOCKER = {"id": "F1", "severity": "blocker", "category": "math", "file": "m.py", "line": 2,
           "issue": "sign flipped", "evidence": "return x - 1"}


def record(repo, agent, store, rep, dismissed=None):
    """What cmd_record writes, without touching the real repository paths."""
    _, paths = cr.changed("main", root=repo)
    rec = {"fingerprint": cr.fingerprint(paths, root=repo, agent=agent), "files": paths,
           "model": "m", "reviewed_at_utc": "t", "summary": "s", "reply": rep,
           "findings": cr.check_reply(rep, paths, root=repo), "dismissed": dismissed or {}}
    store.mkdir(exist_ok=True)
    (store / f"{rec['fingerprint'][:16]}.json").write_text(json.dumps(rec))
    return rec


def test_scope_is_code_only_and_excludes_data(repo):
    r, _ = repo
    _, paths = cr.changed("main", root=r)
    assert paths == ["m.py"]


def test_verify_missing_then_ok_then_stale_after_edit(repo, tmp_path):
    r, agent = repo
    store = tmp_path / "store"
    assert cr.verify("main", store, root=r, agent=agent)["status"] == "MISSING"
    record(r, agent, store, reply())
    assert cr.verify("main", store, root=r, agent=agent)["status"] == "OK"
    (r / "m.py").write_text("def f(x):\n    return x * 2\n")
    assert cr.verify("main", store, root=r, agent=agent)["status"] == "MISSING"


def test_changing_reviewer_instructions_invalidates_review(repo, tmp_path):
    r, agent = repo
    store = tmp_path / "store"
    record(r, agent, store, reply())
    agent.write_text("instructions v2\n")
    assert cr.verify("main", store, root=r, agent=agent)["status"] == "MISSING"


def test_open_blocker_fails_and_dismissal_passes(repo, tmp_path):
    r, agent = repo
    store = tmp_path / "store"
    record(r, agent, store, reply([BLOCKER]))
    assert cr.verify("main", store, root=r, agent=agent)["status"] == "FAILING"
    record(r, agent, store, reply([BLOCKER]), dismissed={"F1": "intended: spec says x - 1"})
    assert cr.verify("main", store, root=r, agent=agent)["status"] == "OK"


def test_finding_with_fabricated_evidence_is_not_counted(repo):
    r, _ = repo
    fake = dict(BLOCKER, evidence="return x / 0")
    (f,) = cr.check_reply(reply([fake]), ["m.py"], root=r)
    assert not f["valid"] and "not found" in f["why"]


def test_reply_must_cover_every_file_in_scope(repo):
    r, _ = repo
    with pytest.raises(cr.SetupError, match="does not cover"):
        cr.check_reply(reply(files=()), ["m.py"], root=r)


def test_bad_severity_is_rejected(repo):
    r, _ = repo
    with pytest.raises(cr.SetupError, match="severity"):
        cr.check_reply(reply([dict(BLOCKER, severity="critical")]), ["m.py"], root=r)


def test_no_code_change_needs_no_review(repo, tmp_path):
    r, agent = repo
    sh(r, "checkout", "-q", "--", ".")
    (r / "m.py").write_text("def f(x):\n    return x + 1\n")
    import shutil
    shutil.rmtree(r / "data")
    assert cr.verify("main", tmp_path / "store", root=r, agent=agent)["status"] == "OK"
