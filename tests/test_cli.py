import subprocess
import sys


def test_version_command_runs():
    result = subprocess.run(
        [sys.executable, "-m", "ktf", "--version"], capture_output=True, text=True, check=True
    )
    assert result.stdout.startswith("ktf ")
