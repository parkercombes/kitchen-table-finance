#!/usr/bin/env bash
# Runs every check. Cloud sessions and pull requests use this same command.
set -uo pipefail
cd "$(dirname "$0")/.."

if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY=python3; fi

failed=0
run() {
  echo "== $1"
  shift
  "$@" || failed=1
}

run "Code style" "$PY" -m ruff check .
run "Tests" "$PY" -m pytest -q
run "Privacy scan" "$PY" scripts/privacy_scan.py
run "Documentation" "$PY" scripts/check_docs.py

if [ "$failed" -ne 0 ]; then
  echo "CHECKS FAILED"
  exit 1
fi
echo "All checks passed"
