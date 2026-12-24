"""The checks themselves must catch the mistakes they exist for."""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


privacy_scan = load("privacy_scan")
check_docs = load("check_docs")


@pytest.fixture
def repo(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    return tmp_path


@pytest.mark.parametrize(
    "name",
    ["june.csv", "KitchenTable.xlsx", "ledger.sqlite", "ledger.sqlite-wal", "settings.yaml",
     "edits.jsonl", ".env.local", "statement.PDF"],
)  # fmt: skip
def test_private_file_types_are_caught(repo, name):
    (repo / name).write_text("made up")
    assert privacy_scan.scan(repo)


# Joined here so that this file does not trip the scan it tests.
@pytest.mark.parametrize(
    "text",
    ["card xxxx" + "1234", "account " + "1234567" + "8901", "alex@" + "realbank.com",
     "https://user:" + "secret" + "@bridge.example.com/x"],
)  # fmt: skip
def test_private_text_is_caught(repo, text):
    (repo / "notes.md").write_text(text)
    assert privacy_scan.scan(repo)


def test_denylist_is_used_but_its_terms_are_not_printed(repo):
    (repo / ".gitignore").write_text(".privacy-denylist\n")
    (repo / ".privacy-denylist").write_text("Zebra Credit\n")
    (repo / "notes.md").write_text("Paid by zebra credit.\n")
    findings = privacy_scan.scan(repo)
    assert len(findings) == 1
    assert "zebra" not in findings[0].lower()


def test_made_up_examples_pass(repo):
    (repo / "notes.md").write_text("Alex paid $100.00 at Example Bank. alex@example.com\n")
    assert privacy_scan.scan(repo) == []


@pytest.mark.parametrize(
    "text",
    ["# A\n\n[gone](missing.md)\n", "# A\n\n[gone](#nowhere)\n", "# A\n\n### Skipped\n",
     "no title\n", "# A\n\n```text\nopen\n"],
)  # fmt: skip
def test_documentation_mistakes_are_caught(tmp_path, text):
    (tmp_path / "page.md").write_text(text)
    assert check_docs.check(tmp_path)


def test_good_documentation_passes(tmp_path):
    (tmp_path / "page.md").write_text("# A\n\n## Part one\n\n[Go](#part-one)\n")
    assert check_docs.check(tmp_path) == []


@pytest.fixture
def stop_hook(tmp_path):
    """Run the cloud hook against a stand-in check command."""
    hook = tmp_path / ".claude" / "hooks" / "check_before_stop.py"
    hook.parent.mkdir(parents=True)
    hook.write_text((ROOT / ".claude/hooks/check_before_stop.py").read_text())
    (tmp_path / "scripts").mkdir()
    (tmp_path / "tmp").mkdir()

    def run(check_exit, active, remote="true"):
        script = f"echo result-{check_exit}\nexit {check_exit}\n"
        (tmp_path / "scripts" / "check.sh").write_text(script)
        env = {**os.environ, "CLAUDE_CODE_REMOTE": remote, "TMPDIR": str(tmp_path / "tmp")}
        return subprocess.run(
            [sys.executable, str(hook)],
            input=json.dumps({"session_id": "demo", "stop_hook_active": active}),
            capture_output=True, text=True, env=env, check=False,
        )  # fmt: skip

    return run


def test_cloud_session_is_sent_back_three_times_then_allowed_to_stop(stop_hook):
    first = stop_hook(1, active=False)
    assert first.returncode == 2
    assert "result-1" in first.stderr
    assert [stop_hook(1, active=True).returncode for _ in range(2)] == [2, 2]
    last = stop_hook(1, active=True)
    assert last.returncode == 0
    assert "still failing" in json.loads(last.stdout)["systemMessage"]


def test_cloud_session_may_stop_when_checks_pass(stop_hook):
    assert stop_hook(0, active=False).returncode == 0


def test_local_session_does_not_run_the_hook(stop_hook):
    assert stop_hook(1, active=False, remote="").returncode == 0
