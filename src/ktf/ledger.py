"""The SQLite database. It can always be rebuilt from `archive/` and `edits.jsonl`."""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from dataclasses import astuple, dataclass
from pathlib import Path

from ktf.bankfiles import BankFile, Transaction, Unreadable
from ktf.entered import Entered
from ktf.errors import START_AGAIN, Stop
from ktf.money import tidy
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
  cents INTEGER NOT NULL, category TEXT REFERENCES categories, notes TEXT, position INTEGER,
  places TEXT);
CREATE TABLE unreadable_amounts (
  id TEXT PRIMARY KEY, account TEXT REFERENCES accounts, date TEXT, description TEXT, text TEXT,
  file TEXT, line INTEGER, sign INTEGER, answer INTEGER, others TEXT, count INTEGER);
CREATE TABLE separate_purchases (question TEXT PRIMARY KEY, count INTEGER);
CREATE TABLE unused_months (account TEXT, month TEXT, PRIMARY KEY (account, month));
CREATE TABLE review_items (id TEXT PRIMARY KEY, question TEXT, suggestion TEXT, about TEXT, answer TEXT);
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
    questions: dict[str, dict]  # question ID to what it is about, and any answer


def connect(path: Path) -> sqlite3.Connection:
    """Open the database for an update. Only one update can run at a time."""
    db = sqlite3.connect(path, isolation_level=None, timeout=2)
    path.chmod(0o600)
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
    """Every total comes from the kept files, so each must be here and read as it was before."""
    if int(meta(db, "entries") or 0) > entries:
        raise Stop("edits.jsonl is missing or shorter than before. Restore it from your backup.")
    here = {(file.account, file.name): file for file in kept}
    for account, name, digest, rows in db.execute(
        "SELECT account, name, digest, rows FROM imported_files"
    ):
        file = here.get((account, name))
        if file and file.digest == digest and len(file.rows) != rows:
            raise Stop(
                f"archive/{account}/{name} gave {rows} transactions before and gives "
                f"{len(file.rows)} now. settings.yaml was probably changed, such as a `leave_out` line. "
                f"Change it back. If the new settings are right, {START_AGAIN}."
            )
        if file is None or file.digest != digest:
            state = "was changed" if file else "is missing"
            raise Stop(
                f"archive/{account}/{name} {state}. Restore it from your backup. "
                f"If you removed it on purpose, {START_AGAIN}."
            )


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
        category = entered.category(t.places)
        if category is None:
            matches = by_rule(entered.rules, t.description)
            category = matches.pop() if len(matches) == 1 else None
        note = entered.note(t.places)
        facts = (t.id, t.account, t.date, t.description, t.cents)
        rows.append((*facts, category, note, position, json.dumps(t.places)))
    many("INSERT INTO transactions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    many(
        "INSERT INTO unreadable_amounts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [astuple(item) for item in unreadable],
    )
    many("INSERT INTO separate_purchases VALUES (?, ?)", entered.separate.items())
    many("INSERT INTO unused_months VALUES (?, ?)", sorted(entered.unused))
    db.execute(
        "INSERT INTO meta VALUES ('history_start', ?)", (settings.history_start.isoformat(),)
    )
    db.execute("INSERT INTO meta VALUES ('closing_day', ?)", (str(settings.closing_day),))
    db.execute("INSERT INTO meta VALUES ('entries', ?)", (str(entered.entries),))


def sheet_rows(db: sqlite3.Connection) -> list[dict]:
    """Return the `Transactions` sheet's rows, in order."""
    found = db.execute(
        "SELECT t.id, t.date, t.account, t.description, t.cents, c.name, t.notes, "
        "t.places "
        "FROM transactions t LEFT JOIN categories c ON c.id = t.category ORDER BY t.position"
    )
    names = ("id", "date", "account", "description", "cents", "category", "notes")
    return [{**dict(zip(names, row)), "places": json.loads(row[-1])} for row in found]


def snapshot(db: sqlite3.Connection) -> Published:
    questions = db.execute("SELECT id, about, answer FROM review_items")
    return Published(
        {row["id"]: row for row in sheet_rows(db)},
        {id: {**json.loads(about), "answer": answer} for id, about, answer in questions},
    )


def remember(db: sqlite3.Connection, number: int) -> None:
    """Keep what this spreadsheet holds, so that the next update can find what a person changed."""
    now = snapshot(db)
    content = json.dumps({"rows": list(now.rows.values()), "questions": now.questions})
    db.execute("DELETE FROM published")
    db.execute("INSERT INTO published VALUES (?, ?)", (number, content))


def recall(db: sqlite3.Connection, number: int) -> Published | None:
    """Return what a spreadsheet was given, or None if this database did not write it."""
    found = db.execute("SELECT content FROM published WHERE number = ?", (number,)).fetchone()
    if found is None:
        return None
    content = json.loads(found[0])
    return Published({row["id"]: row for row in content["rows"]}, content["questions"])
