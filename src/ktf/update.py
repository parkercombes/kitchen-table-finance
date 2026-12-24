"""Run one update: read new bank files and your edits, then write a new spreadsheet.

Every update works the whole ledger out again from `archive/` and `edits.jsonl`. That keeps an
update and a rebuild the same thing, so they cannot give different totals.
"""

from __future__ import annotations

import datetime as dt
import os
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from ktf import bankfiles, edits, entered, ledger, report, settings, workbook
from ktf.errors import Stop

BOOK = "KitchenTable.xlsx"


@dataclass
class Result:
    files: int
    added: int
    changes: int
    questions: int
    months: list[report.Month]
    warnings: list[str] = field(default_factory=list)


def _now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _check_closed(home: Path) -> None:
    for name in (f"~${BOOK}", f".~lock.{BOOK}#"):
        if (home / name).exists():
            raise Stop(
                f"{BOOK} is open. Save and close it, then update again. "
                f"If it is already closed, delete the leftover file {name}."
            )


def _work_out(
    db: sqlite3.Connection,
    rules: settings.Settings,
    files: list[bankfiles.BankFile],
    typed: entered.Entered,
    today: dt.date,
) -> None:
    transactions, unreadable = bankfiles.combine(files, typed.amounts, rules)
    ledger.save(db, rules, files, typed, transactions, unreadable)
    report.ask(db, today)


def _log(db: sqlite3.Connection, step: str, started: str, count: int, message: str = "") -> None:
    db.execute(
        "INSERT INTO job_runs (step, started, ended, status, count, message) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (step, started, _now(), "stopped" if message else "done", count, message),
    )


def run(home: Path, today: dt.date) -> Result:
    rules = settings.load(home)
    _check_closed(home)
    for account in rules.accounts:
        (home / "inbox" / account).mkdir(parents=True, exist_ok=True)
    db = ledger.connect(home / "ledger.sqlite")
    started = _now()
    try:
        return _run(db, home, rules, today)
    except BaseException as error:
        if db.in_transaction:
            db.execute("ROLLBACK")
        reason = str(error) if isinstance(error, Stop) else type(error).__name__
        _log(db, "update", started, 0, reason)
        raise
    finally:
        db.close()


def _run(db: sqlite3.Connection, home: Path, rules: settings.Settings, today: dt.date) -> Result:
    log, book = home / "edits.jsonl", home / BOOK
    before = book.read_bytes() if book.exists() else None
    if before is not None and not log.exists():
        raise Stop("edits.jsonl is missing. Restore it from your backup.")
    typed = entered.load(log)

    started = _now()
    kept = bankfiles.scan(home / "archive", rules)
    ledger.check_nothing_was_lost(db, kept, typed.entries)
    arrived = bankfiles.scan(home / "inbox", rules, new=True)
    new = bankfiles.choose_new(arrived, kept)
    _log(db, "collect", started, len(new))

    started = _now()
    changes: list[dict] = []
    warnings: list[str] = []
    number = None
    if before is not None:
        sheets, number, added = workbook.read(before)
        published = ledger.recall(db, number)
        if published is None:  # the database was deleted, so work out what it held
            _work_out(db, rules, kept, typed, today)
            published = ledger.snapshot(db)
        changes = edits.read_edits(sheets, published, typed)
        for change in changes:
            typed.apply(change)
        typed.entries += bool(changes)
        warnings = [f'The sheet "{name}" is not kept. It is in backups/.' for name in added]
    _log(db, "read edits", started, len(changes))

    started = _now()
    old = {id for (id,) in db.execute("SELECT id FROM transactions")}
    _work_out(db, rules, [*kept, *new], typed, today)
    ids = {id for (id,) in db.execute("SELECT id FROM transactions")}
    questions = db.execute("SELECT count(*) FROM review_items").fetchone()[0]
    _log(db, "categorize", started, len(ids))

    started = _now()
    months = report.monthly(db, today)
    latest = db.execute("SELECT max(number) FROM published").fetchone()[0] or 0
    number = max(latest, number or 0) + 1
    content = workbook.write(db, months, number)
    ledger.remember(db, number)
    db.execute("INSERT INTO meta VALUES ('updated', ?)", (_now(),))
    _log(db, "publish", started, len(months))

    # Nothing outside the database has changed yet. The order below matters: if the computer
    # stops partway, the next update finds every edit and file, and finishes the work.
    _check_closed(home)
    if (book.read_bytes() if book.exists() else None) != before:
        raise Stop(f"{BOOK} changed during the update. Close it, then update again.")
    if before is not None:
        now = dt.datetime.now().astimezone().strftime("%Y-%m-%d-%H%M%S")
        entered.write_safely(home / "backups" / f"KitchenTable-{now}-{number - 1}.xlsx", before)
    entered.append(log, changes, _now())
    for file in new:
        entered.write_safely(home / "archive" / file.account / file.name, file.content)
    db.execute("COMMIT")
    entered.write_safely(book, content)
    for file in arrived:
        os.unlink(file.inbox_path)
    return Result(len(new), len(ids - old), len(changes), questions, months, warnings)
