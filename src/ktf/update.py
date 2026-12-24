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
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from ktf import bankfiles, edits, entered, ledger, money, report, settings, workbook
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
    transactions, unreadable = bankfiles.combine(files, typed.amounts, rules, typed.separate)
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
    for name in ("inbox", "archive", "backups"):  # only this person may look inside
        (home / name).mkdir(exist_ok=True)
        (home / name).chmod(0o700)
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


def _corrected(db: sqlite3.Connection, typed: entered.Entered) -> list[tuple]:
    """Find what each typed amount used to be, if a person has since changed it."""
    found = db.execute(
        "SELECT account, date, description, id, answer, sign FROM unreadable_amounts "
        "WHERE answer IS NOT NULL"
    )
    return [
        (*facts, answer * sign)
        for *facts, id, answer, sign in found
        if typed.amounts.get(id) != answer
    ]


def _check_past(old: dict[str, tuple], now: dict[str, tuple], corrected: list[tuple]) -> None:
    """Only a corrected amount may make an earlier transaction disappear.

    If something else does, settings.yaml has changed in a way that would rewrite the past.
    """
    gone = Counter(facts for id, facts in old.items() if id not in now)
    gone -= Counter(corrected)
    if gone:
        account, date, description, _ = next(iter(gone))
        raise Stop(
            f"This update would change or remove {gone.total()} earlier transactions, such as "
            f"{description} ({account}, {date}). settings.yaml was probably changed. "
            f"Change it back. If the new settings are right, {START_AGAIN}."
        )


def _transactions(db: sqlite3.Connection) -> dict[str, tuple]:
    found = db.execute("SELECT id, account, date, description, cents FROM transactions")
    return {id: tuple(facts) for id, *facts in found}


def _unmatched(typed: entered.Entered, transactions: list[bankfiles.Transaction]) -> list[str]:
    """Name the categories and notes that have no transaction now. They stay in the log."""
    places = {place for transaction in transactions for place in transaction.places}
    left = sorted({typed.about[p] for p in (typed.chosen.keys() | typed.notes.keys()) - places})
    if not left:
        return []
    more = f", and {len(left) - 5} more" if len(left) > 5 else ""
    return [
        "You gave a category or note to transactions that are not here now: "
        + ", ".join(left[:5])
        + f"{more}. Each comes back if its transaction does."
    ]


def _reported(db: sqlite3.Connection, today: dt.date) -> list[report.Month]:
    """Return every month as the last update left it."""
    if ledger.meta(db, "history_start") is None:
        return []  # nothing has been worked out yet
    return report.monthly(db, today)


def _changed(old: list[report.Month], months: list[report.Month]) -> list[str]:
    """Name each month that is gone, and each finished month whose total is different now."""
    final = {m.month: m.total for m in old if m.total.status.startswith("Final")}
    gone = sorted({m.month for m in old} - {m.month for m in months})
    named = []
    if gone:
        last = f" to {report.month_name(gone[-1])}" if len(gone) > 1 else ""
        named.append(
            f"The report no longer includes {report.month_name(gone[0])}{last}. "
            "If you did not mean that, change `history_start` back in settings.yaml."
        )
    return named + [
        f"{month.title} was final with {money.show(final[month.month].spent)} spent. It is now "
        + ("withheld." if month.total.spent is None else f"{money.show(month.total.spent)}.")
        for month in months
        if month.month in final and month.total.spent != final[month.month].spent
    ]


def _run(db: sqlite3.Connection, home: Path, rules: settings.Settings, today: dt.date) -> Result:
    log, book = home / "edits.jsonl", home / BOOK
    before = book.read_bytes() if book.exists() else None
    if before is not None and not log.exists():
        raise Stop("edits.jsonl is missing. Restore it from your backup.")
    typed = entered.load(log)

    started = _now()
    kept = bankfiles.scan(home / "archive", rules, typed.formats)
    ledger.check_nothing_was_lost(db, kept, typed.entries)
    arrived = bankfiles.scan(home / "inbox", rules)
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
        if number > newest:  # ktf saves the log first, so the log can never be behind
            raise Stop(
                f"This {BOOK} is from update {number}, but the latest here is {newest}. It is from "
                "before you started again, or edits.jsonl is an older copy. Put back the "
                f"{BOOK} and edits.jsonl that belong together, or {FRESH_SHEET}."
            )
        if number == newest:
            published = ledger.recall(db, number)
            if published is None:  # the database was deleted, so work out what it held
                _work_out(db, rules, kept, typed, today)
                published = ledger.snapshot(db)
            changes = edits.read_edits(sheets, published, typed)
        elif digest != typed.workbook:
            raise Stop(
                f"This {BOOK} is an older copy (update {number}, and the latest is {newest}), or "
                "it was changed after an update was interrupted. Reading it could undo later "
                f"edits. If you have the latest one, put it back. Otherwise, {FRESH_SHEET}. "
                "Then make any missing changes in the new one."
            )
        else:  # the last update read this same file, so its edits are saved already
            warnings.append(
                f"This {BOOK} is the one from before the last update. Its edits were already "
                "saved. Anything that you typed into a newer copy is not included."
            )
    for change in changes:
        typed.apply(change)
    _log(db, "read edits", started, len(changes))

    started = _now()
    old, earlier = _transactions(db), _reported(db, today)
    corrected = _corrected(db, typed)
    files = [*kept, *new]
    transactions, unreadable = bankfiles.combine(files, typed.amounts, rules, typed.separate)
    now = {t.id: (t.account, t.date, t.description, t.cents) for t in transactions}
    if before is None and not latest:  # the first update, or a person is starting again
        warnings += _unmatched(typed, transactions)
    else:
        _check_past(old, now, corrected)
    typed.entries += 1
    ledger.save(db, rules, files, typed, transactions, unreadable)
    report.ask(db, today)
    questions = db.execute("SELECT count(*) FROM review_items WHERE answer IS NULL").fetchone()[0]
    _log(db, "categorize", started, len(now))

    started = _now()
    months = report.monthly(db, today)
    warnings += _changed(earlier, months)
    number = newest + 1
    content = workbook.write(db, months, number)
    ledger.remember(db, number)
    if edits.read_edits(workbook.read(content)[0], ledger.snapshot(db), typed):
        raise Stop("The new spreadsheet does not match the database. Please report this.")
    db.execute("INSERT INTO meta VALUES ('updated', ?)", (_now(),))
    _log(db, "publish", started, len(months))

    # Nothing outside the database has changed yet. The order below matters: if the computer
    # stops partway, the next update finds every edit and file, and finishes the work.
    _check_closed(home)
    if (book.read_bytes() if book.exists() else None) != before:
        raise Stop(f"{BOOK} changed during the update. Close it, then update again.")
    if before is not None:
        time = dt.datetime.now().astimezone().strftime("%Y-%m-%d-%H%M%S")
        entered.write_safely(home / "backups" / f"KitchenTable-{time}-{number - 1}.xlsx", before)
    entry = {
        "at": _now(),
        "update": number,
        "workbook": digest,
        "files": {f"{file.account}/{file.name}": file.layout for file in new},
        "edits": changes,
    }
    entered.append(log, entry)
    for file in new:
        entered.write_safely(home / "archive" / file.account / file.name, file.content)
    db.execute("COMMIT")
    late = book.read_bytes() if book.exists() else None
    if late is not None and late != before:  # a person saved it in the last moment
        time = dt.datetime.now().astimezone().strftime("%Y-%m-%d-%H%M%S")
        name = f"KitchenTable-{time}-saved-during-update.xlsx"
        entered.write_safely(home / "backups" / name, late)
        warnings.append(
            f"{BOOK} was saved during the update. That copy is backups/{name}. "
            "Make its latest changes again in the new one."
        )
    entered.write_safely(book, content)
    for file in arrived:
        os.unlink(file.inbox_path)
    return Result(len(new), len(now.keys() - old.keys()), len(changes), questions, months, warnings)
