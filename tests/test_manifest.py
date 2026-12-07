"""Safety-net manifest: what enforces the CLAUDE.md rules, and where each layer runs.

Each layer below states where it actually operates. The tests fail if a layer's
config is removed or weakened, so dismantling the safety net shows up as red CI
on the PR that does it.

Where Claude Code runs                    | hook | deny | verifier | CI + protection
------------------------------------------|------|------|----------|----------------
Locally / Remote Control on Tatu's machine| yes  | yes  | yes      | yes (on the PR)
Cloud project thread (claude.ai)          | NO   | NO   | yes      | yes (on the PR)
Any PR, whoever or whatever wrote it      |  -   |  -   |  -       | yes

Sources (verbatim quotes in notes/evidence/claude-code-docs.md):
https://code.claude.com/docs/en/claude-projects  (cloud threads skip repo hooks and
permission rules, but load repo agents) and
https://code.claude.com/docs/en/permissions  (deny rules don't stop a script that
opens files itself).

Branch protection is a GitHub setting, not a file, so it can't be tested here: it
must require the `verify` status check on main for the CI row to be a hard gate.
"""
import json
import re
from dataclasses import dataclass
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Layer:
    name: str
    files: tuple[str, ...]
    local: bool          # Claude Code on Tatu's machine (incl. Remote Control)
    cloud_thread: bool   # cloud project thread on claude.ai
    ci: bool             # GitHub Actions on every PR
    gap: str             # what this layer does not catch


SAFETY_NET = (
    Layer("Stop hook: pytest + claim linter before Claude may finish",
          (".claude/settings.json", ".claude/hooks/stop_checks.py"),
          local=True, cloud_thread=False, ci=False,
          gap="Not run in cloud threads; capped at 8 consecutive blocks per turn."),
    Layer("Deny Edit on data/raw/ and on the hook config",
          (".claude/settings.json",),
          local=True, cloud_thread=False, ci=False,
          gap="Not applied in cloud threads; a script that opens files itself can still write."),
    Layer("Raw-data checksum test",
          ("tests/test_raw_data_integrity.py", "data/raw/MANIFEST.sha256",
           "scripts/update_raw_manifest.py"),
          local=True, cloud_thread=True, ci=True,
          gap="Only a gate where it is run: by the Stop hook locally, by CI on PRs."),
    Layer("Verifier subagent (Read, Grep, Glob only)",
          (".claude/agents/verifier.md",),
          local=True, cloud_thread=True, ci=False,
          gap="Advisory: Claude must choose to call it; its verdict blocks nothing."),
    Layer("CI job `verify`: pytest + claim linter on every PR",
          (".github/workflows/checks.yml", "requirements-dev.txt"),
          local=True, cloud_thread=True, ci=True,
          gap="Blocks merging only if branch protection on main requires `verify`."),
)


def settings() -> dict:
    return json.loads((ROOT / ".claude" / "settings.json").read_text())


@pytest.mark.parametrize("layer", SAFETY_NET, ids=lambda l: l.name)
def test_layer_files_exist(layer):
    missing = [f for f in layer.files if not (ROOT / f).exists()]
    assert not missing, f"{layer.name}: missing {missing}"


def test_every_environment_has_a_hard_gate():
    """Each place Claude can work must be covered by at least one blocking layer."""
    blocking = [l for l in SAFETY_NET if not l.gap.startswith("Advisory")]
    assert any(l.local for l in blocking)
    assert any(l.cloud_thread and l.ci for l in blocking), "cloud threads rely on CI"


# ---- Stop hook -------------------------------------------------------------

def test_stop_hook_registered():
    stop = settings()["hooks"]["Stop"]
    cmds = [h["command"] for g in stop for h in g["hooks"] if h["type"] == "command"]
    assert any("stop_checks.py" in c for c in cmds)


def test_stop_hook_runs_both_checks_and_blocks():
    hook = (ROOT / ".claude" / "hooks" / "stop_checks.py").read_text()
    assert '"pytest", "tests/", "-x"' in hook
    assert '"tests/claim_linter.py", "notes/"' in hook
    assert '"decision": "block"' in hook


# ---- deny rules ------------------------------------------------------------

@pytest.mark.parametrize("rule", [
    "Edit(/data/raw/**)",
    "Edit(/.claude/settings.json)",
    "Edit(/.claude/hooks/**)",
])
def test_deny_rule_present(rule):
    assert rule in settings()["permissions"]["deny"]


def test_no_allow_rule_reopens_raw_data():
    allow = settings().get("permissions", {}).get("allow", [])
    assert not [r for r in allow if "data/raw" in r]


# ---- verifier --------------------------------------------------------------

def test_verifier_is_read_only():
    text = (ROOT / ".claude" / "agents" / "verifier.md").read_text()
    front = text.split("---")[1]
    tools = re.search(r"^tools:\s*(.+)$", front, re.M).group(1)
    assert sorted(t.strip() for t in tools.split(",")) == ["Glob", "Grep", "Read"]
    assert not re.search(r"^(permissionMode|disallowedTools):", front, re.M)


# ---- CI --------------------------------------------------------------------

def test_ci_workflow_runs_checks_on_prs():
    wf = (ROOT / ".github" / "workflows" / "checks.yml").read_text()
    assert re.search(r"^on:\s*\n(?:\s+.*\n)*?\s+pull_request:", wf, re.M), "must run on pull_request"
    assert re.search(r"^jobs:\s*\n\s+verify:", wf, re.M), "job id must stay `verify` (protect-main ruleset)"
    assert "python -m pytest tests/ -x" in wf
    assert "python tests/claim_linter.py notes/" in wf
    assert "continue-on-error" not in wf
    assert "pytest" in (ROOT / "requirements-dev.txt").read_text()
