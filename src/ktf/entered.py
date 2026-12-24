"""Everything a person entered, and the log that keeps it."""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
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
    chosen: dict[str, str] = field(default_factory=dict)  # place to category ID
    notes: dict[str, str] = field(default_factory=dict)  # place to note
    about: dict[str, str] = field(default_factory=dict)  # place to words that a person knows
    amounts: dict[str, int] = field(default_factory=dict)  # question ID to cents
    separate: dict[str, int] = field(default_factory=dict)  # question ID to confirmed rows
    unused: set[tuple[str, str]] = field(default_factory=set)  # account and month
    formats: dict[str, str] = field(default_factory=dict)  # kept file to its format's name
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
            values = self.chosen if kind == "category" else self.notes
            for place in edit["places"]:
                self.about[place] = edit["about"]
                if edit["value"] is None:
                    values.pop(place, None)
                else:
                    values[place] = edit["value"]
        elif kind == "amount":
            if edit["cents"] is None:
                self.amounts.pop(edit["question"], None)
            else:
                self.amounts[edit["question"]] = edit["cents"]
        elif kind == "separate":
            if edit["value"] is None:
                self.separate.pop(edit["question"], None)
            else:
                self.separate[edit["question"]] = edit["value"]
        elif kind == "no activity":
            place = (edit["account"], edit["month"])
            (self.unused.add if edit["value"] else self.unused.discard)(place)
        else:
            raise ValueError(kind)

    def category(self, places: Iterable[str]) -> str | None:
        """Return the category that a person chose, unless it has since been removed."""
        known = {row["id"] for row in self.categories}
        return next((self.chosen[p] for p in places if self.chosen.get(p) in known), None)

    def note(self, places: Iterable[str]) -> str | None:
        return next((self.notes[place] for place in places if place in self.notes), None)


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
            entered.formats.update(entry["files"])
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
    """Add one line for this update, even with no edits, so that update numbers never repeat."""
    earlier = path.read_bytes() if path.exists() else b""
    write_safely(path, earlier + (json.dumps(entry, ensure_ascii=False) + "\n").encode())
