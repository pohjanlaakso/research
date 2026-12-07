#!/usr/bin/env bash
# Setup script for the Claude Code cloud environment (paste into the environment's
# "setup script" field, or run it there). Installs the Python dependencies.
set -euo pipefail
python3 -m pip install --quiet -r requirements-dev.txt
