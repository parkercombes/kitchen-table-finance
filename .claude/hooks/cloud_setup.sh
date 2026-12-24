#!/usr/bin/env bash
# SessionStart hook: install what scripts/check.sh needs. Cloud sessions only.
[ "${CLAUDE_CODE_REMOTE:-}" = "true" ] || exit 0
cd "$(dirname "$0")/../.." || exit 1
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -m pip install -q -e '.[dev]' >&2
