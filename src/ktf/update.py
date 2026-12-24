"""Run one update: read new bank files and your edits, then write a new spreadsheet.

Every update works the whole ledger out again from `archive/` and `edits.jsonl`. That keeps an
update and a rebuild the same thing, so they cannot give different totals.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import os
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from ktf import bankfiles, edits, entered, ledger, report, settings, workbook
from ktf.errors import FRESH_SHEET, START_AGAIN, Stop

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
        reason = str(error) if isinstance(error, Stop) else type(error).__name__
        with contextlib.suppress(sqlite3.Error):  # the first error is the one to report
            if db.in_transaction:
                db.execute("ROLLBACK")
            _log(db, "update", started, 0, reason)
        if isinstance(error, sqlite3.Error):
            raise Stop(
                f"The database cannot be used: {error}. Check that the disk is not full. "
                "If it is damaged, delete ledger.sqlite and update again. "
                "It is rebuilt from archive/ and edits.jsonl."
            ) from error
        raise
    finally:
        db.close()


def _amount_changes(db: sqlite3.Connection, typed: entered.Entered) -> list[tuple]:
    """Find typed amounts that a person has since corrected. Each has its old and new value."""
    found = db.execute(
        "SELECT account, date, description, id, answer, sign FROM unreadable_amounts "
        "WHERE answer IS NOT NULL ORDER BY id"
    ).fetchall()
    changes = []
    for *facts, id, answer, sign in found:
        now = typed.amounts.get(id)
        if now != answer:
            changes.append((*facts, answer * sign, None if now is None else now * sign))
    return changes


def _follow(
    old: dict[str, tuple], now: dict[str, tuple], corrected: list[tuple]
) -> dict[str, str | None]:
    """Match each transaction whose amount was corrected with the one that replaces it.

    Nothing else may make a transaction disappear. If something does, settings.yaml has changed
    in a way that would rewrite the past.
    """
    gone, came = defaultdict(list), defaultdict(list)
    for id, facts in old.items():
        if id not in now:
            gone[facts].append(id)
    for id, facts in now.items():
        if id not in old:
            came[facts].append(id)
    moved = {}
    for *facts, was, new in corrected:
        if gone[(*facts, was)]:
            places = came[(*facts, new)]
            moved[gone[(*facts, was)].pop()] = places.pop() if places else None
    lost = [facts for facts, ids in gone.items() for _ in ids]
    if lost:
        account, date, description, _ = lost[0]
        raise Stop(
            f"This update would change or remove {len(lost)} earlier transactions, such as "
            f"{description} ({account}, {date}). settings.yaml was probably changed. "
            f"Change it back. If the new settings are right, {START_AGAIN}."
        )
    return moved


def _transactions(db: sqlite3.Connection) -> dict[str, tuple]:
    found = db.execute("SELECT id, account, date, description, cents FROM transactions")
    return {id: tuple(facts) for id, *facts in found}


def _move(typed: entered.Entered, moved: dict[str, str | None]) -> list[dict]:
    """Give a corrected transaction the category and note that a person gave the old one."""
    changes = []
    for old, new in moved.items():
        for kind, place in (("category", typed.chosen), ("note", typed.notes)):
            if old in place:
                if new and new not in place:
                    changes.append({"kind": kind, "transaction": new, "value": place[old]})
                changes.append({"kind": kind, "transaction": old, "value": None})
    return changes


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
    number = 0
    digest = hashlib.sha256(before).hexdigest() if before is not None else ""
    latest = db.execute("SELECT max(number) FROM published").fetchone()[0] or 0
    newest = max(latest, typed.number)
    if before is not None:
        sheets, number, added = workbook.read(before)
        warnings = [f"The {name} is not kept. It is in backups/." for name in added]
        if number >= newest:
            published = ledger.recall(db, number)
            if published is None:  # the database was deleted, so work out what it held
                _work_out(db, rules, kept, typed, today)
                published = ledger.snapshot(db)
            changes = edits.read_edits(sheets, published, typed)
        elif digest not in (typed.workbook, ledger.meta(db, "read")):
            raise Stop(
                f"This {BOOK} is an older copy (update {number}, and the latest is {newest}). "
                f"Reading it could undo later edits. Put the latest one back, or {FRESH_SHEET}. "
                "Then make any missing changes in the new one."
            )
        # Otherwise the last update was interrupted after it read this same file, so its edits
        # are saved already.
    for change in changes:
        typed.apply(change)
    _log(db, "read edits", started, len(changes))

    started = _now()
    old = _transactions(db)
    corrected = _amount_changes(db, typed)
    files = [*kept, *new]
    transactions, unreadable = bankfiles.combine(files, typed.amounts, rules)
    ids = {transaction.id for transaction in transactions}
    if before is None and not latest:
        # A person moved both files away to start again, so an edit may have nothing to match.
        left = sorted((typed.chosen.keys() | typed.notes.keys()) - ids)
        extra = _move(typed, dict.fromkeys(left))
        if left:
            warnings.append(
                f"{len(left)} earlier transactions no longer exist, so their categories and "
                "notes were left out."
            )
    else:
        now = {t.id: (t.account, t.date, t.description, t.cents) for t in transactions}
        extra = _move(typed, _follow(old, now, corrected))
    for change in extra:
        typed.apply(change)
    changes += extra
    typed.entries += bool(changes)
    ledger.save(db, rules, files, typed, transactions, unreadable)
    report.ask(db, today)
    questions = db.execute("SELECT count(*) FROM review_items WHERE answer IS NULL").fetchone()[0]
    _log(db, "categorize", started, len(ids))

    started = _now()
    months = report.monthly(db, today)
    number = max(newest, number) + 1
    content = workbook.write(db, months, number)
    ledger.remember(db, number)
    if edits.read_edits(workbook.read(content)[0], ledger.snapshot(db), typed):
        raise Stop("The new spreadsheet does not match the database. Please report this.")
    db.execute("INSERT INTO meta VALUES ('updated', ?), ('read', ?)", (_now(), digest))
    _log(db, "publish", started, len(months))

    # Nothing outside the database has changed yet. The order below matters: if the computer
    # stops partway, the next update finds every edit and file, and finishes the work.
    _check_closed(home)
    if (book.read_bytes() if book.exists() else None) != before:
        raise Stop(f"{BOOK} changed during the update. Close it, then update again.")
    if before is not None:
        now = dt.datetime.now().astimezone().strftime("%Y-%m-%d-%H%M%S")
        entered.write_safely(home / "backups" / f"KitchenTable-{now}-{number - 1}.xlsx", before)
    entered.append(log, {"at": _now(), "update": number, "workbook": digest, "edits": changes})
    for file in new:
        entered.write_safely(home / "archive" / file.account / file.name, file.content)
    db.execute("COMMIT")
    entered.write_safely(book, content)
    for file in arrived:
        os.unlink(file.inbox_path)
    return Result(len(new), len(ids - old.keys()), len(changes), questions, months, warnings)
