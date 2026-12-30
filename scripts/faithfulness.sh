#!/usr/bin/env bash
# Check a sample of published stories against the pages they cite.
# With no arguments it runs `check`. See faithfulness/README.md.
set -euo pipefail
cd "$(dirname "$0")/.."

exec python3 faithfulness/run.py "${@:-check}"
