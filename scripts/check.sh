#!/usr/bin/env bash
# The one check command: lint, tests, page structure, mailbox leaks. CI runs this too.
set -euo pipefail
cd "$(dirname "$0")/.."

if command -v ruff >/dev/null; then
  ruff=(ruff)
elif command -v uvx >/dev/null; then
  ruff=(uvx "$(grep '^ruff==' requirements-dev.txt | sed 's/==/@/')")
else
  echo "ruff not found: pip install -r requirements-dev.txt" >&2
  exit 1
fi

"${ruff[@]}" check .
python3 -m unittest discover -s digest-routine
python3 digest-routine/check-structure.py
python3 digest-routine/leakscan.py
