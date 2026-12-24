"""Stop hook for cloud sessions: send the session back to work while checks fail.

Nobody watches a cloud session, so it must not finish on broken checks. After three
tries it may stop, with a visible warning, because a fourth rarely helps.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

TRIES = 3


def main() -> int:
    if os.environ.get("CLAUDE_CODE_REMOTE") != "true":
        return 0
    event = json.load(sys.stdin)
    session = re.sub(r"\W", "", event.get("session_id", "")) or "unknown"
    counter = Path(tempfile.gettempdir()) / f"ktf-check-{session}"
    if not event.get("stop_hook_active"):
        counter.unlink(missing_ok=True)

    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        ["bash", str(root / "scripts" / "check.sh")],
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        counter.unlink(missing_ok=True)
        return 0

    used = int(counter.read_text()) if counter.exists() else 0
    if used >= TRIES:
        print(json.dumps({"systemMessage": "scripts/check.sh is still failing after three tries."}))
        return 0
    counter.write_text(str(used + 1))
    output = (result.stdout + result.stderr)[-4000:]
    print(f"scripts/check.sh failed. Fix the cause, not the check.\n{output}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
