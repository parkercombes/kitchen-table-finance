"""Work out what a person changed in the spreadsheet since `ktf` last wrote it."""

from __future__ import annotations

import datetime as dt
import re

from ktf import money
from ktf.entered import Entered
from ktf.errors import FRESH_SHEET, stop_if
from ktf.ledger import Published
from ktf.money import tidy

TYPES = {"expense": "Expense", "income": "Income", "transfer": "Transfer"}
TAKEN = {"total", "problem", "note"}  # other lines on the Monthly sheet use these names


def text(value: object) -> str:
    """Read a cell as text. A whole number typed into a text column stays whole."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return tidy(str(value))


def _month(value: object) -> str | None:
    """Read a month. Spreadsheet programs often turn 2026-06 into a date."""
    if isinstance(value, (dt.date, dt.datetime)):
        return value.strftime("%Y-%m")
    return text(value) if re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", text(value)) else None


def _months_due(value: object) -> str | list[int] | None:
    given = text(value)
    if given.casefold() == "all":
        return "all"
    parts = re.split(r"[,; ]+", given.strip(",; "))
    if not all(part.isascii() and part.isdigit() and 1 <= int(part) <= 12 for part in parts):
        return None
    return sorted({int(part) for part in parts})


# Questions that one fixed answer settles.
WORDS = {"no activity": "No activity", "separate": "Separate"}


class Reader:
    def __init__(self, sheets: dict[str, list[dict]], before: Published, entered: Entered):
        self.sheets = sheets
        self.before = before
        self.entered = entered
        self.problems: list[str] = []
        self.edits: list[dict] = []
        # Other sheets still show a category's old name in the update that renames it.
        self.old_names = {row["name"].casefold(): row["id"] for row in entered.categories}
        self.categories: list[dict] = []

    def read(self) -> list[dict]:
        """Return the edits to log. Stop, listing every problem, if anything is unclear."""
        self._check_bank_data()
        stop_if(self.problems)  # damaged bank data comes first, because the rest depends on it
        self._read_categories()
        stop_if(self.problems)
        self._read_transactions()
        self._read_rules()
        self._read_budget()
        self._read_bills()
        self._read_answers()
        self._read_corrections()
        self._check_removed_categories()
        stop_if(self.problems)
        return self.edits

    def _check_bank_data(self) -> None:
        seen = set()
        for row in self.sheets["Transactions"]:
            where = f"Transactions row {row['row']}"
            id = text(row["ID"])
            was = self.before.rows.get(id)
            if was is None:
                self.problems.append(
                    f"{where} ({text(row['Description']) or 'no description'}) was not written by "
                    "ktf. Transactions come only from bank files. If a file is missing from "
                    f"archive/, restore it. Otherwise, {FRESH_SHEET}."
                )
                continue
            if id in seen:
                self.problems.append(f"{where} ({was['description']}) appears twice.")
            seen.add(id)
            date = row["Date"]
            if isinstance(date, dt.datetime):
                date = date.date()
            now = {
                "date": date.isoformat() if isinstance(date, dt.date) else text(date),
                "account": text(row["Account"]),
                "description": text(row["Description"]),
                "cents": money.from_cell(row["Amount"]),
            }
            for name, value in now.items():
                if value != was[name]:
                    old = money.show(was[name]) if name == "cents" else was[name]
                    new = text(row["Amount"]) if name == "cents" else value
                    label = "amount" if name == "cents" else name
                    self.problems.append(
                        f"{where} ({was['description']}): the {label} was {old} and is now "
                        f"{new or 'blank'}. Change it back."
                    )
        for id, was in self.before.rows.items():
            if id not in seen:
                self.problems.append(
                    f"A transaction was deleted: {was['date']}, {was['account']}, "
                    f"{was['description']}, {money.show(was['cents'])}. Put it back, or "
                    f"{FRESH_SHEET}."
                )

    def _read_categories(self) -> None:
        known = {row["id"]: row for row in self.entered.categories}
        given = self.sheets["Categories"]
        used = {text(row["ID"]) for row in given}
        last = self.entered.last_category
        ids, names = set(), set()
        for row in given:
            where = f"Categories row {row['row']}"
            id, name = text(row["ID"]), text(row["Name"])
            kind = TYPES.get(text(row["Type"]).casefold())
            if not name:
                self.problems.append(f"{where} has no name.")
            elif name.casefold() in TAKEN:
                self.problems.append(f"{where}: {name} is used by the report. Choose another name.")
            elif name.casefold() in names:
                self.problems.append(f"{where}: {name} is listed twice.")
            if kind is None:
                self.problems.append(
                    f"{where} ({name}) needs a type: Expense, Income, or Transfer."
                )
            if not id:
                same = self.old_names.get(name.casefold())
                if same and same not in used:
                    id = same
                else:
                    last += 1
                    id = f"C{last}"
            elif id not in known:
                self.problems.append(f"{where} ({name}): leave the ID blank for a new category.")
            if id in ids:
                self.problems.append(f"{where} ({name}): the ID {id} is used twice.")
            ids.add(id)
            names.add(name.casefold())
            self.categories.append(
                {"id": id, "name": name, "group": text(row["Group"]), "type": kind}
            )
        self.new_names = {row["name"].casefold(): row["id"] for row in self.categories}
        self.types = {row["id"]: row["type"] for row in self.categories}
        self._table("categories", self.categories)

    def _table(self, kind: str, rows: list[dict]) -> None:
        if rows != getattr(self.entered, kind):
            self.edits.append({"kind": kind, "rows": rows})

    def _category(self, name: str, where: str) -> str | None:
        """Find a category by its name now, or by its name before a rename."""
        found = self.new_names.get(name.casefold())
        old = self.old_names.get(name.casefold())
        if found and old in self.types and found != old:
            self.problems.append(
                f"{where}: {name} is now the name of a different category, so this is unclear. "
                "Rename categories in one update, and change this line in the next."
            )
            return None
        found = found or (old if old in self.types else None)
        if found is None:
            self.problems.append(f"{where}: {name or 'a blank'} is not on the Categories sheet.")
        return found

    def _choose(self, kind: str, id: str, value: str | None) -> None:
        was = self.before.rows[id]
        about = f"{was['date']} {was['description']}"
        self.edits.append({"kind": kind, "places": was["places"], "about": about, "value": value})

    def _read_transactions(self) -> None:
        self.chosen: dict[str, str | None] = {}
        for row in self.sheets["Transactions"]:
            id = text(row["ID"])
            was = self.before.rows[id]
            name = text(row["Category"])
            if name.casefold() != (was["category"] or "").casefold():
                where = f"Transactions row {row['row']} ({was['description']})"
                category = self._category(name, where) if name else None
                if category != self.entered.category(was["places"]):
                    self._choose("category", id, category)
                self.chosen[id] = category
            note = text(row["Notes"])
            if note != text(was["notes"]) and note != (self.entered.note(was["places"]) or ""):
                self._choose("note", id, note or None)

    def _read_rules(self) -> None:
        old = {row["id"]: row["name"].casefold() for row in self.entered.categories}
        before = {row["text"].casefold(): row["category"] for row in self.entered.rules}
        rows, seen = [], set()
        for row in self.sheets["Rules"]:
            where = f"Rules row {row['row']}"
            wanted, name = text(row["Text"]), text(row["Category"])
            if not wanted:
                self.problems.append(f"{where} has no text to match.")
                continue
            if wanted.casefold() in seen:
                self.problems.append(f"{where}: {wanted} is listed twice.")
            seen.add(wanted.casefold())
            same = before.get(wanted.casefold())
            if same in self.types and name.casefold() == old[same]:
                category = same  # not changed, even if the category was renamed
            else:
                category = self._category(name, where)
            rows.append({"text": wanted, "category": category})
        self._table("rules", rows)

    def _read_budget(self) -> None:
        old = {row["id"]: row["name"].casefold() for row in self.entered.categories}
        before = {
            (old[row["category"]], row["start"], row["cents"]): row["category"]
            for row in self.entered.budget
        }
        rows, seen = [], set()
        for row in self.sheets["Budget"]:
            name = text(row["Category"])
            where = f"Budget row {row['row']} ({name or 'no category'})"
            cents = money.from_cell(row["Monthly amount"])
            start = _month(row["Start month"])
            if cents is None or cents < 0:
                self.problems.append(f"{where}: the monthly amount is blank or cannot be read.")
            if start is None:
                self.problems.append(f"{where}: the start month must look like 2026-06.")
            category = before.get((name.casefold(), start, cents))  # an unchanged line
            if category not in self.types:
                category = self._category(name, where)
            if category and self.types[category] != "Expense":
                self.problems.append(f"{where}: only an Expense category can have a budget.")
            if category and (category, start) in seen:
                self.problems.append(
                    f"{where}: {start} is listed twice. If you also renamed a category, do that in "
                    "one update, and change this line in the next."
                )
            seen.add((category, start))
            rows.append({"category": category, "cents": cents, "start": start})
        self._table("budget", rows)

    def _read_bills(self) -> None:
        rows, seen = [], set()
        for row in self.sheets["Expected bills"]:
            name, wanted = text(row["Name"]), text(row["Text to match"])
            where = f"Expected bills row {row['row']} ({name or 'no name'})"
            usual, end = text(row["Usual amount"]), text(row["End month"])
            bill = {
                "name": name,
                "text": wanted,
                "cents": money.from_cell(row["Usual amount"]) if usual else None,
                "months": _months_due(row["Months due"]),
                "start": _month(row["Start month"]),
                "end": _month(row["End month"]) if end else None,
            }
            if not name or name.casefold() in seen:
                self.problems.append(f"{where} needs a name of its own.")
            seen.add(name.casefold())
            if not wanted:
                self.problems.append(f"{where} has no text to match.")
            if usual and bill["cents"] is None:
                self.problems.append(f"{where}: the usual amount cannot be read.")
            if bill["months"] is None:
                self.problems.append(f'{where}: months due must be "all" or numbers such as 1, 7.')
            if bill["start"] is None or (end and bill["end"] is None):
                self.problems.append(f"{where}: the start and end months must look like 2026-06.")
            rows.append(bill)
        self._table("bills", rows)

    def _read_answers(self) -> None:
        for row in self.sheets["Review"]:
            answer = text(row["Answer"])
            if not answer:
                continue
            id = text(row["ID"])
            where = f"Review row {row['row']}"
            about = self.before.questions.get(id)
            if about is None or about["answer"] is not None:
                self.problems.append(f"{where}: this question is out of date. Clear the answer.")
            elif about["kind"] == "amount":
                cents = money.from_cell(row["Answer"])
                if cents is None:
                    self.problems.append(f"{where}: the amount {answer} cannot be read.")
                else:
                    self.edits.append({"kind": "amount", "question": id, "cents": cents})
            elif about["kind"] in WORDS:
                word = WORDS[about["kind"]]
                if answer.casefold().strip('."') != word.casefold():
                    self.problems.append(f'{where}: the answer must be "{word}".')
                else:
                    self._confirm(about, True)
            else:
                category = self._category(answer, where)
                for transaction in about["transactions"]:
                    # A choice made on the Transactions sheet is more specific, so it wins.
                    if transaction in self.chosen:
                        continue
                    self._choose("category", transaction, category)

    def _confirm(self, about: dict, yes: bool) -> None:
        if about["kind"] == "separate":
            value = about["count"] if yes else None
            self.edits.append({"kind": "separate", "question": about["question"], "value": value})
        else:
            place = {"account": about["account"], "month": about["month"]}
            self.edits.append(
                {"kind": "no activity", **place, "value": "No activity" if yes else None}
            )

    def _read_corrections(self) -> None:
        """Read the Answers sheet, where an earlier answer can be changed or cleared."""
        left = {id for id, about in self.before.questions.items() if about["answer"] is not None}
        for row in self.sheets["Answers"]:
            where = f"Answers row {row['row']}"
            id, answer = text(row["ID"]), text(row["Answer"])
            if id not in left:
                self.problems.append(f"{where} was not written by ktf, or appears twice.")
                continue
            left.remove(id)
            about = self.before.questions[id]
            if about["kind"] == "amount":
                cents = money.from_cell(row["Answer"])
                if answer and cents is None:
                    self.problems.append(f"{where}: the amount {answer} cannot be read.")
                elif cents != money.parse(about["answer"]):
                    self.edits.append({"kind": "amount", "question": id, "cents": cents})
            elif not answer:
                self._confirm(about, False)
            elif answer.casefold().strip('."') != WORDS[about["kind"]].casefold():
                word = WORDS[about["kind"]]
                self.problems.append(f'{where}: write "{word}", or clear the answer.')
        if left:
            self.problems.append(
                "A row was deleted from the Answers sheet. Put it back. To be asked again, "
                "clear its answer instead."
            )

    def _check_removed_categories(self) -> None:
        """A category cannot go while a person's own choices still use it."""
        chosen = [
            self.chosen.get(id, self.entered.category(was["places"]))
            for id, was in self.before.rows.items()
        ]
        for row in self.entered.categories:
            uses = sum(category == row["id"] for category in chosen)
            if row["id"] not in self.types and uses:
                self.problems.append(
                    f"The category {row['name']} was removed, but {uses} transactions use it. "
                    "Put it back, or give them another category first."
                )


def read_edits(sheets: dict[str, list[dict]], before: Published, entered: Entered) -> list[dict]:
    return Reader(sheets, before, entered).read()
