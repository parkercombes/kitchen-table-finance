"""Expect failure from the tests of milestones that are not built yet."""

from pathlib import Path

import pytest

HERE = Path(__file__).parent


def pytest_collection_modifyitems(items):
    lines = (HERE / "pending.txt").read_text(encoding="utf-8").splitlines()
    pending = {line.strip() for line in lines if line.strip() and not line.startswith("#")}
    for item in items:
        if HERE in item.path.parents and item.path.relative_to(HERE).parts[0] in pending:
            item.add_marker(pytest.mark.xfail(strict=True, reason="milestone not built yet"))
