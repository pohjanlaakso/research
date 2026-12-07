"""Fail if the enforcement config itself is weakened."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def settings():
    return json.loads((ROOT / ".claude" / "settings.json").read_text())


def test_raw_data_write_denied():
    assert "Edit(/data/raw/**)" in settings()["permissions"]["deny"]


def test_stop_hook_runs_checks():
    stop = settings()["hooks"]["Stop"]
    cmds = [h["command"] for group in stop for h in group["hooks"] if h["type"] == "command"]
    assert any("stop_checks.py" in c for c in cmds)
    hook = (ROOT / ".claude" / "hooks" / "stop_checks.py").read_text()
    assert '"pytest", "tests/", "-x"' in hook
    assert '"tests/claim_linter.py", "notes/"' in hook


def test_verifier_is_read_only():
    text = (ROOT / ".claude" / "agents" / "verifier.md").read_text()
    front = text.split("---")[1]
    tools = re.search(r"^tools:\s*(.+)$", front, re.M).group(1)
    assert sorted(t.strip() for t in tools.split(",")) == ["Glob", "Grep", "Read"]
