"""Everything a person entered, and the log that keeps it."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from ktf.errors import Stop

TABLES = ("categories", "rules", "budget", "bills")


@dataclass
class Entered:
    """What a person has entered so far, worked out by replaying the log in order."""

    categories: list[dict] = field(default_factory=list)  # id, name, group, type
    rules: list[dict] = field(default_factory=list)  # text, category
    budget: list[dict] = field(default_factory=list)  # category, cents, start
    bills: list[dict] = field(default_factory=list)  # name, text, cents, months, start, end
    chosen: dict[str, str] = field(default_factory=dict)  # transaction ID to category ID
    notes: dict[str, str] = field(default_factory=dict)  # transaction ID to note
    amounts: dict[str, int] = field(default_factory=dict)  # question ID to cents
    unused: set[tuple[str, str]] = field(default_factory=set)  # account and month
    last_category: int = 0
    entries: int = 0

    def apply(self, edit: dict) -> None:
        kind = edit["kind"]
        if kind in TABLES:
            setattr(self, kind, edit["rows"])
            if kind == "categories":
                numbers = [int(row["id"][1:]) for row in edit["rows"]]
                self.last_category = max([self.last_category, *numbers])
        elif kind in ("category", "note"):
            place = self.chosen if kind == "category" else self.notes
            if edit["value"] is None:
                place.pop(edit["transaction"], None)
            else:
                place[edit["transaction"]] = edit["value"]
        elif kind == "amount":
            self.amounts[edit["question"]] = edit["cents"]
        elif kind == "no activity":
            self.unused.add((edit["account"], edit["month"]))
        else:
            raise ValueError(kind)


def load(path: Path) -> Entered:
    entered = Entered()
    if not path.exists():
        return entered
    for number, line in enumerate(path.read_text(encoding="utf-8").rstrip("\n").split("\n"), 1):
        if not line:
            continue
        try:
            for edit in json.loads(line)["edits"]:
                entered.apply(edit)
        except (ValueError, KeyError, TypeError):
            raise Stop(
                f"edits.jsonl line {number} is damaged. Restore the file from your own backup."
            ) from None
        entered.entries += 1
    return entered


def write_safely(path: Path, content: bytes) -> None:
    """Write a whole file, or leave the old one as it was."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.new")
    with open(temporary, "wb") as file:
        file.write(content)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, path)


def append(path: Path, edits: list[dict], at: str) -> None:
    """Add one line for this update. The earlier lines are kept exactly as they were."""
    earlier = path.read_bytes() if path.exists() else b""
    if edits or not path.exists():
        line = json.dumps({"at": at, "edits": edits}, ensure_ascii=False) + "\n" if edits else ""
        write_safely(path, earlier + line.encode())
