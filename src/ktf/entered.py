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
    number: int = 0  # the update that added the last line
    workbook: str = ""  # the digest of the spreadsheet that line was read from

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
            if edit["cents"] is None:
                self.amounts.pop(edit["question"], None)
            else:
                self.amounts[edit["question"]] = edit["cents"]
        elif kind == "no activity":
            place = (edit["account"], edit["month"])
            (self.unused.add if edit["value"] else self.unused.discard)(place)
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
            entry = json.loads(line)
            for edit in entry["edits"]:
                entered.apply(edit)
            entered.number, entered.workbook = entry["update"], entry["workbook"]
        except (ValueError, KeyError, TypeError):
            raise Stop(
                f"edits.jsonl line {number} is damaged. Restore the file from your own backup."
            ) from None
        entered.entries += 1
    return entered


def write_safely(path: Path, content: bytes) -> None:
    """Write a whole file that only its owner can read, or leave the old one as it was."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.new")
    temporary.unlink(missing_ok=True)
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
        file.write(content)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, path)


def append(path: Path, entry: dict) -> None:
    """Add one line for this update. The earlier lines are kept exactly as they were."""
    earlier = path.read_bytes() if path.exists() else b""
    if entry["edits"]:
        write_safely(path, earlier + (json.dumps(entry, ensure_ascii=False) + "\n").encode())
    elif not path.exists():
        write_safely(path, b"")
