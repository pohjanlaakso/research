#!/usr/bin/env python3
"""Stop hook: run the CLAUDE.md checks before Claude may end its turn.

Runs `pytest tests/ -x` and `python tests/claim_linter.py notes/`. If either
fails (or cannot run), prints {"decision": "block", "reason": ...} so Claude
Code sends Claude back to work with the failing output as its instructions.
Fails closed: a missing pytest or linter blocks, it does not pass.

Claude Code itself caps consecutive Stop-hook continuations (8 by default,
CLAUDE_CODE_STOP_HOOK_BLOCK_CAP), so a check that can never pass cannot loop
forever; it ends the turn with the failure visible.
Docs: https://code.claude.com/docs/en/hooks (Stop event, decision control).
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
TAIL = 4000  # characters of output to hand back per failing check


def run(cmd: list[str]) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=540)
    except FileNotFoundError as e:
        return 127, f"could not run {cmd[0]}: {e}"
    except subprocess.TimeoutExpired:
        return 124, f"timed out: {' '.join(cmd)}"
    return p.returncode, (p.stdout + p.stderr)


def main() -> int:
    try:
        json.load(sys.stdin)  # Stop input; read so the pipe is drained
    except Exception:
        pass

    py = sys.executable or "python3"
    checks = [
        ("pytest tests/ -x", [py, "-m", "pytest", "tests/", "-x", "-q"]),
        ("python tests/claim_linter.py notes/", [py, "tests/claim_linter.py", "notes/"]),
    ]
    failures = []
    for label, cmd in checks:
        code, out = run(cmd)
        # pytest exit 5 = no tests collected; that is a failure here too
        if code != 0:
            failures.append(f"$ {label}\n(exit {code})\n{out[-TAIL:]}")

    if not failures:
        return 0

    reason = (
        "You are not done: the required checks from CLAUDE.md failed. Fix the cause "
        "(back every number with results/results.json produced by code, every URL "
        "with a quote in notes/evidence/), do not weaken the tests, linter, hooks or "
        "settings, then finish again. When you report, quote the command and its "
        "output, not 'checks pass'.\n\n" + "\n\n".join(failures)
    )
    print(json.dumps({"decision": "block", "reason": reason}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
