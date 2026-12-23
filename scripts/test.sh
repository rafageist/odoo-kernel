#!/usr/bin/env bash
# Run tests locally. Default: offline unit tests only (cheap). Examples:
#   scripts/test.sh                                   # unit tests
#   scripts/test.sh tests/integration -m "not heavy and not browser"
# Heavy addon matrices, the full community addons path and browser tests are meant for CI.
set -euo pipefail
HERE=$(cd "$(dirname "$0")/.." && pwd)
cd "$HERE"
PY=python3; [ -x "$HERE/work/venv/bin/python" ] && PY="$HERE/work/venv/bin/python"
if [ $# -eq 0 ]; then exec "$PY" -m pytest tests/unit -q; fi
"$HERE/scripts/bootstrap.sh"
exec "$HERE/work/venv/bin/python" -m pytest "$@"
