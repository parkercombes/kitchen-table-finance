"""Read bank files by column name, and combine them without counting anything twice."""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path

from ktf import money
from ktf.errors import Stop, stop_if
from ktf.money import tidy
from ktf.settings import Format, Settings


def key(prefix: str, *parts: object) -> str:
    """Make an ID that depends only on its parts, so that a rebuild gives the same one."""
    text = json.dumps(parts, ensure_ascii=False)
    return prefix + hashlib.sha256(text.encode()).hexdigest()[:16]


@dataclass(frozen=True)
class Row:
    line: int
    date: str
    description: str
    cents: int | None  # as the bank signs it; None if it cannot be read
    text: str


@dataclass(frozen=True)
class BankFile:
    account: str
    name: str
    digest: str
    rows: tuple[Row, ...]
    layout: str  # the name of the format it was read with
    sign: int
    content: bytes
    inbox_path: Path | None = None


@dataclass(frozen=True)
class Transaction:
    id: str
    account: str
    date: str
    description: str
    cents: int
    places: tuple[str, ...]  # the IDs that a person's category and note are kept under


@dataclass(frozen=True)
class Unreadable:
    id: str
    account: str
    date: str
    description: str
    text: str
    file: str
    line: int
    sign: int  # turns the bank's sign into ours
    answer: int | None  # what a person typed, as the bank signs it
    others: str = ""  # amounts that may be the same purchase, so that it is counted twice
    count: int = 0  # how many such rows there are, for a person to confirm


def _date(text: str, style: str) -> dt.date | None:
    try:
        return dt.datetime.strptime(text.strip(), style).date()  # noqa: DTZ007 - no time zone
    except ValueError:
        return None


def _layout(
    table: list[dict], header: list[str], formats: tuple[Format, ...], where: str, used: str
) -> Format:
    """Find the format whose columns are all in this file, and that can read its dates."""
    fits = [f for f in formats if all(header.count(column) == 1 for column in f.columns)]
    if len(fits) > 1:
        fits = [f for f in fits if all(_date(row[f.date], f.date_style) for row in table)] or fits[
            -1:
        ]
    if len(fits) > 1:
        # A format that also names every column of the others describes the file more fully.
        fullest = max(fits, key=lambda layout: len(layout.columns))
        others = [set(layout.columns) for layout in fits if layout is not fullest]
        if all(columns < set(fullest.columns) for columns in others):
            return fullest
        before = [layout for layout in fits if layout.name == used]
        if before:  # a kept file is read as it was when it was imported
            return before[0]
        names = " and ".join(layout.name for layout in fits)
        raise Stop(
            f"{where} fits more than one format: {names}. Their columns match, and both can read "
            "its dates. If they differ in how a date is written, download a file that also covers "
            "a day after the 12th. If they differ only in `money_out`, ktf cannot import it yet."
        )
    if fits:
        return fits[0]
    problems = []
    for column in formats[-1].columns:
        if header.count(column) != 1:
            found = "is missing" if column not in header else "appears twice"
            problems.append(f"the column `{column}` {found}")
    raise Stop(
        f"{where}: {' and '.join(problems)}. The file has: {', '.join(header) or 'nothing'}. "
        "If the bank changed its file, add a second format for this account in settings.yaml, "
        "and keep the first."
    )


def _table(text: str, where: str) -> tuple[list[str], list[tuple[int, dict]]]:
    """Match every value to its column's name. Each row keeps its line number."""
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    table: list[tuple[int, dict]] = []
    problems: list[str] = []
    try:
        header = [column.strip() for column in next(reader, [])]
        for fields in reader:
            if not any(field.strip() for field in fields):
                continue
            extra = any(field.strip() for field in fields[len(header) :])
            if extra or len(fields) < len(header):
                problems.append(
                    f"{where} line {reader.line_num} has {len(fields)} values for {len(header)} "
                    "columns, so they cannot be matched to the right columns"
                )
                continue
            table.append((reader.line_num, dict(zip(header, fields))))
    except csv.Error as error:
        raise Stop(f"{where} line {reader.line_num} is not valid CSV: {error}.") from None
    stop_if(problems)
    return header, table


def read(
    content: bytes, account: str, name: str, settings: Settings, new: bool, used: str
) -> tuple[list[Row], Format]:
    where = f"{account}/{name}"
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Stop(f"{where} is not plain UTF-8 text. Download it again as CSV.") from None
    header, table = _table(text, where)
    formats = settings.accounts[account]
    layout = _layout([values for _, values in table], header, formats, where, used)
    pending = [f.left_out[0] for f in formats if f.left_out]
    if new and pending and not layout.left_out and not layout.keeps_all:
        raise Stop(
            f"{where} fits the format {layout.name}, which has no `leave_out`, so pending "
            f"transactions could be counted. The file has: {', '.join(header)}. If the bank "
            f"renamed the column `{pending[-1]}`, add a format with the new name. If this file "
            f"has no pending transactions, add `leave_out: none` to {layout.name}."
        )
    rows: list[Row] = []
    problems: list[str] = []
    for line, values in table:
        if layout.left_out:
            column, skipped = layout.left_out
            if values[column].strip().casefold() in skipped:
                continue
        date = _date(values[layout.date], layout.date_style)
        if date is None:
            problems.append(f"{where} line {line}: the date {values[layout.date]!r} cannot be read")
            continue
        if not 1990 <= date.year <= 2099:
            problems.append(f"{where} line {line}: the date {date} cannot be right")
            continue
        shown = tidy(values[layout.amount])
        description = tidy(values[layout.description]) or "(no description)"
        rows.append(Row(line, date.isoformat(), description, money.parse(shown), shown))
    stop_if(problems)
    return rows, layout


def _open(path: Path, account: str, settings: Settings, used: dict[str, str] | None) -> BankFile:
    content = path.read_bytes()
    new = used is None
    before = "" if new else used.get(f"{account}/{path.name}", "")
    rows, layout = read(content, account, path.name, settings, new, before)
    digest = hashlib.sha256(content).hexdigest()
    inbox = path if new else None
    return BankFile(
        account, path.name, digest, tuple(rows), layout.name, layout.sign, content, inbox
    )


def scan(folder: Path, settings: Settings, used: dict[str, str] | None = None) -> list[BankFile]:
    """Read every bank file in `inbox/` or `archive/`, which hold one folder per account.

    `used` names the format of each kept file. Leave it out for new files.
    """
    files: list[BankFile] = []
    problems: list[str] = []
    for place in sorted(folder.iterdir()) if folder.is_dir() else []:
        if place.name.startswith((".", "~$")):
            continue
        if not place.is_dir():
            problems.append(
                f"{folder.name}/{place.name} must be inside an account's folder, "
                f"such as {folder.name}/{next(iter(settings.accounts))}/"
            )
            continue
        paths = [path for path in sorted(place.iterdir()) if not path.name.startswith((".", "~$"))]
        account = unicodedata.normalize("NFC", place.name)
        if paths and account not in settings.accounts:
            problems.append(
                f"{folder.name}/{place.name} has files, but settings.yaml has no such account"
            )
            continue
        for path in paths:
            if path.is_dir() or path.suffix.lower() != ".csv":
                problems.append(f"{folder.name}/{place.name}/{path.name} is not a CSV file")
                continue
            try:
                files.append(_open(path, account, settings, used))
            except Stop as error:
                problems.append(str(error).removeprefix("- "))
    stop_if(problems)
    return files


def _plain(name: str) -> str:
    """Some disks treat names as the same if they differ only in capitals or accent encoding."""
    return unicodedata.normalize("NFC", name).casefold()


def choose_new(arrived: Iterable[BankFile], kept: list[BankFile]) -> list[BankFile]:
    """Leave out files that are already kept, and give the rest names that are free."""
    chosen: list[BankFile] = []
    for file in arrived:
        others = [*kept, *chosen]
        same = [other for other in others if other.digest == file.digest]
        if any(other.account == file.account for other in same):
            continue
        if same and file.rows:
            raise Stop(
                f"{file.account}/{file.name} is the same file as {same[0].account}/{same[0].name}. "
                "Check which account it belongs to."
            )
        taken = {_plain(other.name) for other in others if other.account == file.account}
        if _plain(file.name) in taken:
            path = Path(file.name)
            name = f"{path.stem}-{file.digest[:8]}{path.suffix}"
            file = replace(file, name=name)
        chosen.append(file)
    return chosen


def combine(
    files: Iterable[BankFile],
    typed: dict[str, int],
    settings: Settings,
    separate: dict[str, int] | None = None,
) -> tuple[list[Transaction], list[Unreadable]]:
    """Combine files that may overlap.

    Identical rows inside one file are all real. The same rows in another file are repeats, so
    the highest count in any one file is kept. `typed` holds amounts that a person supplied.

    A typed amount can be corrected later, which changes its transaction's ID. Its category and
    note are therefore kept under the question's ID, which stays the same.

    A bank may later send the real amount, and it may differ from the typed one. If one day has
    more rows with a description than any one file does, the typed amount may be a repeat, so a
    person is asked. `separate` holds the number of rows that a person confirmed.
    """
    most: Counter[tuple[str, str, str, int]] = Counter()
    readable: Counter[tuple[str, str, str, int]] = Counter()
    asked: dict[str, tuple[tuple[str, str, str, int], int]] = {}
    unreadable: dict[str, Unreadable] = {}
    in_one_file: Counter[tuple[str, str, str]] = Counter()
    for file in sorted(files, key=lambda file: (file.account, file.name)):
        here = Counter(
            (file.account, row.date, row.description, row.cents * file.sign)
            for row in file.rows
            if row.cents is not None
        )
        readable |= here
        in_one_file |= Counter((file.account, row.date, row.description) for row in file.rows)
        unclear: Counter[tuple[str, str, str]] = Counter()
        for row in file.rows:
            if row.cents is not None:
                continue
            same = (row.date, row.description, row.text)
            unclear[same] += 1
            question = key("A", file.account, *same, unclear[same])
            cents = typed.get(question)
            unreadable.setdefault(
                question,
                Unreadable(question, file.account, *same, file.name, row.line, file.sign, cents),
            )
            if cents is None:
                continue
            facts = (file.account, row.date, row.description, cents * file.sign)
            here[facts] += 1
            _, copy = asked.get(question, (facts, 0))
            asked[question] = (facts, max(copy, here[facts]))
        most |= here
    amounts = defaultdict(list)
    for (*place, cents), count in most.items():
        amounts[tuple(place)] += [cents] * count
    for question, ((*place, cents), copy) in asked.items():
        rows = amounts[tuple(place)]
        backed = copy <= readable[(*place, cents)]  # a file has this same amount
        if backed or len(rows) <= max(in_one_file[tuple(place)], (separate or {}).get(question, 0)):
            continue
        item = unreadable[question]
        others = rows.copy()
        others.remove(cents)
        shown = ", ".join(money.show(other * item.sign) for other in sorted(others))
        unreadable[question] = replace(item, others=shown, count=len(rows))
    questions = defaultdict(list)
    for question, place in asked.items():
        questions[place].append(question)
    transactions = []
    for facts, count in most.items():
        for copy in range(1, count + 1):
            id = key("T", *facts, copy)
            own = [id] if copy <= readable[facts] else []
            places = tuple(own + questions[(facts, copy)]) or (id,)
            transactions.append(Transaction(id, *facts, places))
    order = list(settings.accounts)
    transactions.sort(key=lambda t: (t.date, order.index(t.account), t.description, t.cents, t.id))
    return transactions, list(unreadable.values())
