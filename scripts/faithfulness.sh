#!/bin/sh
# Check a sample of published stories against the pages they cite.
# With no command it runs `check`. See faithfulness/README.md.
set -eu
cd "$(dirname "$0")/.."

exec python3 faithfulness/run.py "$@"
