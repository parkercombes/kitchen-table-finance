"""The monthly budget. The spreadsheet and the web page both use this, so they cannot disagree."""

from __future__ import annotations

import calendar
import datetime as dt
import json
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, replace

from ktf import money
from ktf.bankfiles import key
from ktf.ledger import by_rule, meta
from ktf.money import tidy

MOST_NOTES = 3


@dataclass(frozen=True)
class Line:
    name: str
    budget: int | None
    spent: int | None
    difference: int | None
    status: str = ""


@dataclass(frozen=True)
class Month:
    month: str
    lines: list[Line]
    total: Line
    problem: str | None
    notes: list[str]

    @property
    def title(self) -> str:
        return month_name(self.month)


def today() -> dt.date:
    """Return the date on this computer."""
    return dt.datetime.now().astimezone().date()


def month_name(month: str) -> str:
    return dt.date.fromisoformat(f"{month}-01").strftime("%B %Y")


def count(number: int, thing: str) -> str:
    return f"{number} {thing}" if number == 1 else f"{number} {thing}s"


def months_between(first: str, last: str) -> list[str]:
    year, month = map(int, first.split("-"))
    found = []
    while f"{year:04}-{month:02}" <= last:
        found.append(f"{year:04}-{month:02}")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return found


def last_day(month: str) -> dt.date:
    year, number = map(int, month.split("-"))
    return dt.date(year, number, calendar.monthrange(year, number)[1])


def _silent_accounts(db: sqlite3.Connection, month: str) -> list[str]:
    """Return accounts with nothing in a month, unless a person confirmed that."""
    found = db.execute(
        """SELECT name FROM accounts a WHERE
        NOT EXISTS (SELECT 1 FROM transactions
          WHERE account = a.name AND substr(date, 1, 7) = :month AND date >= :start)
        AND NOT EXISTS (SELECT 1 FROM unreadable_amounts
          WHERE account = a.name AND substr(date, 1, 7) = :month AND date >= :start)
        AND NOT EXISTS (SELECT 1 FROM unused_months WHERE account = a.name AND month = :month)
        ORDER BY position""",
        {"month": month, "start": meta(db, "history_start")},
    )
    return [name for (name,) in found]


def _missing_bills(db: sqlite3.Connection, month: str, descriptions: list[str]) -> list[str]:
    notes = []
    bills = db.execute(
        "SELECT name, text, cents, months, start, end FROM expected_bills ORDER BY position"
    )
    for name, text, cents, due, start, end in bills:
        due = json.loads(due)
        if due != "all" and int(month[5:]) not in due:
            continue
        if month < start or (end and month > end):
            continue
        if not any(tidy(text).casefold() in description for description in descriptions):
            usual = f", usually {money.show(cents)}," if cents is not None else ""
            notes.append(f"The expected bill {name}{usual} did not arrive.")
    return notes


def monthly(db: sqlite3.Connection, today: dt.date) -> list[Month]:
    """Work out every month from the history start, with the newest first."""
    start = meta(db, "history_start")
    latest = db.execute("SELECT max(date) FROM transactions").fetchone()[0] or ""
    last = max(today.isoformat(), latest)[:7]
    return [_month(db, month, today) for month in reversed(months_between(start[:7], last))]


def _month(db: sqlite3.Connection, month: str, today: dt.date) -> Month:
    start = meta(db, "history_start")
    found = db.execute(
        "SELECT t.cents, t.description, t.category, c.type FROM transactions t "
        "LEFT JOIN categories c ON c.id = t.category "
        "WHERE substr(t.date, 1, 7) = ? AND t.date >= ?",
        (month, start),
    ).fetchall()
    spent: dict[str, int] = defaultdict(int)
    for cents, _, category, kind in found:
        if kind == "Expense":
            spent[category] -= cents
    targets = dict(
        db.execute(
            "SELECT category, cents FROM budget_targets WHERE start <= ? ORDER BY start", (month,)
        )
    )

    lines = []
    for category, name in db.execute(
        "SELECT id, name FROM categories WHERE type = 'Expense' ORDER BY position"
    ):
        if category in targets:
            budget, used = targets[category], spent[category]
            lines.append(Line(name, budget, used, budget - used))
        elif category in spent:
            lines.append(Line(name, None, spent[category], None, "No budget set"))

    uncategorized = sum(category is None for _, _, category, _ in found)
    unreadable = db.execute(
        "SELECT count(*) FROM unreadable_amounts "
        "WHERE substr(date, 1, 7) = ? AND date >= ? AND answer IS NULL",
        (month, start),
    ).fetchone()[0]
    doubtful = db.execute(
        "SELECT count(*) FROM unreadable_amounts "
        "WHERE substr(date, 1, 7) = ? AND date >= ? AND others != ''",
        (month, start),
    ).fetchone()[0]
    silent = _silent_accounts(db, month)
    problems = [
        f"{account} has no transactions for {month_name(month)}. Import its file, or answer "
        "the question on the Review sheet."
        for account in silent
    ]
    if unreadable:
        problems.append(
            f"{count(unreadable, 'amount')} cannot be read. Answer on the Review sheet."
        )
    if doubtful:
        problems.append(
            f"{count(doubtful, 'purchase')} may be counted twice. Answer on the Review sheet."
        )
    if uncategorized:
        problems.append(
            f"{count(uncategorized, 'transaction')} without a category. Answer on the Review sheet."
        )

    budget = sum(targets.values()) if targets else None
    total = sum(spent.values())
    difference = None if budget is None else budget - total
    if today <= last_day(month):
        gaps = [f"nothing yet from {account}" for account in silent]
        if unreadable + uncategorized:
            gaps.append(f"{count(unreadable + uncategorized, 'transaction')} in review not counted")
        if doubtful:
            gaps.append(f"{count(doubtful, 'purchase')} that may be counted twice")
        status = f"So far, with {' and '.join(gaps)}" if gaps else "So far"
        return Month(month, lines, Line("Total", budget, total, difference, status), None, [])

    notes = _missing_bills(db, month, [text.casefold() for cents, text, *_ in found if cents < 0])
    closes = last_day(month) + dt.timedelta(days=int(meta(db, "closing_day")))
    if problems:
        status, total, difference = "Withheld", None, None
        # A category line can be wrong for the same reason as the total, so it says so.
        lines = [replace(line, status=f"Incomplete. {line.status}".strip()) for line in lines]
    elif today < closes:
        status = f"Not final until {closes}"
    else:
        status = "Final"
    more = [
        count(hidden, f"more {kind}")
        for hidden, kind in ((len(problems) - 1, "problem"), (len(notes) - MOST_NOTES, "note"))
        if hidden > 0
    ]
    if more:
        status += f" ({' and '.join(more)})"
    line = Line("Total", budget, total, difference, status)
    return Month(month, lines, line, problems[0] if problems else None, notes[:MOST_NOTES])


def ask(db: sqlite3.Connection, today: dt.date) -> None:
    """List what only a person can answer, and the answers that a person may want to correct."""
    start = meta(db, "history_start")
    items: list[tuple[str, str, str, dict, str | None]] = []
    for id, account, date, description, text, file, line, answer, others, rows in db.execute(
        "SELECT id, account, date, description, text, file, line, answer, others, count "
        "FROM unreadable_amounts WHERE date >= ? ORDER BY account, file, line",
        (start,),
    ):
        question = f"{file} line {line} ({account}, {date}, {description}): " + (
            f'the amount "{text}" cannot be read.' if text else "the amount is blank."
        )
        advice = "Type the correct amount, with the plus or minus sign this bank uses."
        given = None if answer is None else money.show(answer)
        items.append((id, question, advice, {"kind": "amount"}, given))
        if others:
            question = (
                f"{account}, {date}, {description}: you typed {given}, and there is also {others}. "
                "Is one purchase counted twice?"
            )
            advice = (
                "If so, change your answer on the Answers sheet to the bank's amount. "
                'If they are different purchases, answer "Separate".'
            )
            about = {"kind": "separate", "question": id, "count": rows}
            items.append((key("S", id), question, advice, about, None))
    for id, account, date, description, answer in db.execute(
        "SELECT id, account, date, description, answer FROM unreadable_amounts "
        "JOIN separate_purchases ON question = id WHERE others = '' AND answer IS NOT NULL"
    ):
        question = f"{account}, {date}, {description}: is {money.show(answer)} its own purchase?"
        about = {"kind": "separate", "question": id}
        items.append((key("S", id), question, "", about, "Separate"))
    for month in months_between(start[:7], today.isoformat()[:7]):
        if today <= last_day(month):
            continue
        for account in _silent_accounts(db, month):
            question = f"{account} has no transactions for {month}. Was it used that month?"
            advice = 'If its file is missing, import it. If it was not used, answer "No activity".'
            about = {"kind": "no activity", "account": account, "month": month}
            items.append((key("Q", account, month), question, advice, about, None))
    for account, month in db.execute("SELECT account, month FROM unused_months ORDER BY month"):
        question = f"{account} had no transactions for {month}. Was it used that month?"
        about = {"kind": "no activity", "account": account, "month": month}
        items.append((key("Q", account, month), question, "", about, "No activity"))

    rules = [
        {"text": text, "category": category}
        for text, category in db.execute("SELECT text, category FROM category_rules")
    ]
    groups: dict[str, list[tuple[str, int, str]]] = defaultdict(list)
    for id, date, description, cents in db.execute(
        "SELECT id, date, description, cents FROM transactions "
        "WHERE category IS NULL AND date >= ? ORDER BY position",
        (start,),
    ):
        groups[description].append((id, cents, date))
    for description, group in groups.items():
        dates = sorted({date for _, _, date in group})
        when = dates[0] if len(dates) == 1 else f"{dates[0]} to {dates[-1]}"
        total = money.show(sum(cents for _, cents, _ in group))
        question = (
            f"{description} ({count(len(group), 'transaction')}, {total}, {when}): which category?"
        )
        tied = len(by_rule(rules, description)) > 1
        advice = "Two of your rules disagree. " if tied else ""
        advice += "Type a category. To cover future ones too, add a line to the Rules sheet."
        about = {"kind": "category", "transactions": [id for id, _, _ in group]}
        items.append((key("Q", description), question, advice, about, None))
    db.executemany(
        "INSERT INTO review_items VALUES (?, ?, ?, ?, ?)",
        [
            (id, asked, advice, json.dumps(about), given)
            for id, asked, advice, about, given in items
        ],
    )
