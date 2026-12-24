"""The SQLite database. It can always be rebuilt from `archive/` and `edits.jsonl`."""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from ktf.bankfiles import BankFile, Transaction, Unreadable, tidy
from ktf.entered import Entered
from ktf.errors import Stop
from ktf.settings import Settings

VERSION = 1
SCHEMA = """
CREATE TABLE meta (name TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE imported_files (
  account TEXT, name TEXT, digest TEXT, rows INTEGER, PRIMARY KEY (account, name));
CREATE TABLE accounts (name TEXT PRIMARY KEY, position INTEGER);
CREATE TABLE categories (
  id TEXT PRIMARY KEY, name TEXT, group_name TEXT,
  type TEXT CHECK (type IN ('Expense', 'Income', 'Transfer')), position INTEGER);
CREATE TABLE category_rules (text TEXT PRIMARY KEY, category TEXT REFERENCES categories);
CREATE TABLE budget_targets (
  category TEXT REFERENCES categories, start TEXT, cents INTEGER, PRIMARY KEY (category, start));
CREATE TABLE expected_bills (
  name TEXT PRIMARY KEY, text TEXT, cents INTEGER, months TEXT, start TEXT, end TEXT,
  position INTEGER);
CREATE TABLE transactions (
  id TEXT PRIMARY KEY, account TEXT REFERENCES accounts, date TEXT, description TEXT,
  cents INTEGER NOT NULL, category TEXT REFERENCES categories, notes TEXT, position INTEGER);
CREATE TABLE unreadable_amounts (
  id TEXT PRIMARY KEY, account TEXT REFERENCES accounts, date TEXT, description TEXT, text TEXT,
  file TEXT, line INTEGER);
CREATE TABLE unused_months (account TEXT, month TEXT, PRIMARY KEY (account, month));
CREATE TABLE review_items (id TEXT PRIMARY KEY, question TEXT, suggestion TEXT, about TEXT);
CREATE TABLE published (number INTEGER PRIMARY KEY, content TEXT);
CREATE TABLE job_runs (
  id INTEGER PRIMARY KEY, step TEXT, started TEXT, ended TEXT, status TEXT, count INTEGER,
  message TEXT);
"""
KEPT = {"published", "job_runs"}


@dataclass
class Published:
    """What the spreadsheet held when `ktf` last wrote it."""

    rows: dict[str, dict]  # transaction ID to its row
    questions: dict[str, dict]  # question ID to what it is about
    names: dict[str, str]  # category ID to its name at the time


def connect(path: Path) -> sqlite3.Connection:
    """Open the database for an update. Only one update can run at a time."""
    db = sqlite3.connect(path, isolation_level=None, timeout=2)
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        db.execute("BEGIN IMMEDIATE")
        if version != VERSION:
            tables = db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
            for (table,) in tables:
                db.execute(f'DROP TABLE "{table}"')
            for statement in SCHEMA.split(";"):
                db.execute(statement)
            db.execute(f"PRAGMA user_version = {VERSION}")
            db.execute("COMMIT")
            db.execute("BEGIN IMMEDIATE")
    except sqlite3.OperationalError as error:
        db.close()
        raise Stop(f"The database is in use or cannot be opened: {error}.") from None
    except sqlite3.DatabaseError:
        db.close()
        raise Stop(
            "ledger.sqlite is damaged. Delete it and update again. "
            "It is rebuilt from archive/ and edits.jsonl."
        ) from None
    return db


def meta(db: sqlite3.Connection, name: str) -> str | None:
    row = db.execute("SELECT value FROM meta WHERE name = ?", (name,)).fetchone()
    return row[0] if row else None


def check_nothing_was_lost(db: sqlite3.Connection, kept: list[BankFile], entries: int) -> None:
    """Totals are worked out from the kept files each time, so a lost file must not go unseen."""
    if int(meta(db, "entries") or 0) > entries:
        raise Stop("edits.jsonl is missing or shorter than before. Restore it from your backup.")
    here = {(file.account, file.name): file.digest for file in kept}
    for account, name, digest in db.execute("SELECT account, name, digest FROM imported_files"):
        if here.get((account, name)) != digest:
            state = "was changed" if (account, name) in here else "is missing"
            raise Stop(f"archive/{account}/{name} {state}. Restore it from your backup.")


def by_rule(rules: list[dict], description: str) -> set[str]:
    """Return the categories of the longest matching rule. More than one means a tie."""
    text = description.casefold()
    found = defaultdict(set)
    for rule in rules:
        wanted = tidy(rule["text"]).casefold()
        if wanted in text:
            found[len(wanted)].add(rule["category"])
    return found[max(found)] if found else set()


def save(
    db: sqlite3.Connection,
    settings: Settings,
    files: list[BankFile],
    entered: Entered,
    transactions: list[Transaction],
    unreadable: list[Unreadable],
) -> None:
    """Replace the ledger inside the open database transaction."""
    ids = {transaction.id for transaction in transactions}
    lost = len((set(entered.chosen) | set(entered.notes)) - ids)
    if lost:
        raise Stop(
            f"{lost} transactions that you edited are no longer in your bank files. "
            "Check whether settings.yaml or archive/ was changed, and change it back."
        )
    for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
        if table not in KEPT:
            db.execute(f'DELETE FROM "{table}"')
    many = db.executemany
    many("INSERT INTO accounts VALUES (?, ?)", [(n, i) for i, n in enumerate(settings.accounts)])
    many(
        "INSERT INTO imported_files VALUES (?, ?, ?, ?)",
        [(f.account, f.name, f.digest, len(f.rows)) for f in files],
    )
    many(
        "INSERT INTO categories VALUES (:id, :name, :group, :type, :position)",
        [{**row, "position": i} for i, row in enumerate(entered.categories)],
    )
    many("INSERT INTO category_rules VALUES (:text, :category)", entered.rules)
    many("INSERT INTO budget_targets VALUES (:category, :start, :cents)", entered.budget)
    many(
        "INSERT INTO expected_bills VALUES (:name, :text, :cents, :months, :start, :end, :i)",
        [
            {**row, "months": json.dumps(row["months"]), "i": i}
            for i, row in enumerate(entered.bills)
        ],
    )
    rows = []
    for position, t in enumerate(transactions):
        category = entered.chosen.get(t.id)
        if category is None:
            matches = by_rule(entered.rules, t.description)
            category = matches.pop() if len(matches) == 1 else None
        note = entered.notes.get(t.id)
        rows.append((t.id, t.account, t.date, t.description, t.cents, category, note, position))
    many("INSERT INTO transactions VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
    many(
        "INSERT INTO unreadable_amounts VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(u.id, u.account, u.date, u.description, u.text, u.file, u.line) for u in unreadable],
    )
    many("INSERT INTO unused_months VALUES (?, ?)", sorted(entered.unused))
    db.execute(
        "INSERT INTO meta VALUES ('history_start', ?)", (settings.history_start.isoformat(),)
    )
    db.execute("INSERT INTO meta VALUES ('closing_day', ?)", (str(settings.closing_day),))
    db.execute("INSERT INTO meta VALUES ('entries', ?)", (str(entered.entries),))


def sheet_rows(db: sqlite3.Connection) -> list[dict]:
    """Return the `Transactions` sheet's rows, in order."""
    found = db.execute(
        "SELECT t.id, t.date, t.account, t.description, t.cents, c.name, t.notes "
        "FROM transactions t LEFT JOIN categories c ON c.id = t.category ORDER BY t.position"
    )
    names = ("id", "date", "account", "description", "cents", "category", "notes")
    return [dict(zip(names, row)) for row in found]


def snapshot(db: sqlite3.Connection) -> Published:
    questions = db.execute("SELECT id, about FROM review_items")
    return Published(
        {row["id"]: row for row in sheet_rows(db)},
        {id: json.loads(about) for id, about in questions},
        dict(db.execute("SELECT id, name FROM categories")),
    )


def remember(db: sqlite3.Connection, number: int) -> None:
    """Keep what this spreadsheet and the one before it held.

    If an update is interrupted, the older spreadsheet is still in place, and its rows must be
    compared with what it was given.
    """
    now = snapshot(db)
    content = json.dumps(
        {"rows": list(now.rows.values()), "questions": now.questions, "names": now.names}
    )
    db.execute("INSERT INTO published VALUES (?, ?)", (number, content))
    db.execute("DELETE FROM published WHERE number < ?", (number - 1,))


def recall(db: sqlite3.Connection, number: int | None) -> Published | None:
    """Return what a spreadsheet was given, using the latest one if its number is unknown."""
    latest = db.execute("SELECT max(number) FROM published").fetchone()[0]
    if latest is None or (number or 0) > latest:
        return None
    found = db.execute("SELECT content FROM published WHERE number = ?", (number,)).fetchone()
    found = (
        found or db.execute("SELECT content FROM published WHERE number = ?", (latest,)).fetchone()
    )
    content = json.loads(found[0])
    return Published(
        {row["id"]: row for row in content["rows"]}, content["questions"], content["names"]
    )
