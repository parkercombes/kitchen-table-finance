"""Read bank files by column name, and combine them without counting anything twice."""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import unicodedata
from collections import Counter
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


def _layout(header: list[str], formats: tuple[Format, ...], where: str) -> Format:
    """Find the format whose columns are all in this file."""
    fits = [f for f in formats if all(header.count(column) == 1 for column in f.columns)]
    if len(fits) > 1:
        # A format that also names every column of the others describes the file more fully.
        fullest = max(fits, key=lambda layout: len(layout.columns))
        others = [set(layout.columns) for layout in fits if layout is not fullest]
        if all(columns < set(fullest.columns) for columns in others):
            return fullest
        names = " and ".join(layout.name for layout in fits)
        raise Stop(f"{where} fits more than one format: {names}. Use formats that differ.")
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


def read(content: bytes, account: str, name: str, settings: Settings) -> tuple[list[Row], int]:
    where = f"{account}/{name}"
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Stop(f"{where} is not plain UTF-8 text. Download it again as CSV.") from None
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    rows: list[Row] = []
    problems: list[str] = []
    try:
        header = [column.strip() for column in next(reader, [])]
        layout = _layout(header, settings.accounts[account], where)
        for fields in reader:
            line = reader.line_num
            if not any(field.strip() for field in fields):
                continue
            extra = any(field.strip() for field in fields[len(header) :])
            if extra or len(fields) < len(header):
                problems.append(
                    f"{where} line {line} has {len(fields)} values for {len(header)} columns, "
                    "so they cannot be matched to the right columns"
                )
                continue
            values = dict(zip(header, fields))
            if layout.left_out:
                column, skipped = layout.left_out
                if values[column].strip().casefold() in skipped:
                    continue
            try:
                read_as = dt.datetime.strptime(  # noqa: DTZ007 - a bank date has no time zone
                    values[layout.date].strip(), layout.date_style
                )
            except ValueError:
                problems.append(
                    f"{where} line {line}: the date {values[layout.date]!r} cannot be read"
                )
                continue
            date = read_as.date()
            if not 1990 <= date.year <= 2099:
                problems.append(f"{where} line {line}: the date {date} cannot be right")
                continue
            shown = tidy(values[layout.amount])
            description = tidy(values[layout.description]) or "(no description)"
            rows.append(Row(line, date.isoformat(), description, money.parse(shown), shown))
    except csv.Error as error:
        raise Stop(f"{where} line {reader.line_num} is not valid CSV: {error}.") from None
    stop_if(problems)
    return rows, layout.sign


def _open(path: Path, account: str, settings: Settings, new: bool) -> BankFile:
    content = path.read_bytes()
    rows, sign = read(content, account, path.name, settings)
    digest = hashlib.sha256(content).hexdigest()
    return BankFile(account, path.name, digest, tuple(rows), sign, content, path if new else None)


def scan(folder: Path, settings: Settings, new: bool = False) -> list[BankFile]:
    """Read every bank file in `inbox/` or `archive/`, which hold one folder per account."""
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
                files.append(_open(path, account, settings, new))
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
    files: Iterable[BankFile], typed: dict[str, int], settings: Settings
) -> tuple[list[Transaction], list[Unreadable]]:
    """Combine files that may overlap.

    Identical rows inside one file are all real. The same rows in another file are repeats, so
    the highest count in any one file is kept. `typed` holds amounts that a person supplied.
    """
    most: Counter[tuple[str, str, str, int]] = Counter()
    unreadable: dict[str, Unreadable] = {}
    for file in sorted(files, key=lambda file: (file.account, file.name)):
        here: Counter[tuple[str, str, str, int]] = Counter()
        unclear: Counter[tuple[str, str, str]] = Counter()
        for row in file.rows:
            cents = row.cents
            if cents is None:
                same = (row.date, row.description, row.text)
                unclear[same] += 1
                question = key("A", file.account, *same, unclear[same])
                cents = typed.get(question)
                unreadable.setdefault(
                    question,
                    Unreadable(
                        question, file.account, *same, file.name, row.line, file.sign, cents
                    ),
                )
                if cents is None:
                    continue
            here[(file.account, row.date, row.description, cents * file.sign)] += 1
        most |= here
    transactions = [
        Transaction(key("T", *facts, copy), *facts)
        for facts, count in most.items()
        for copy in range(1, count + 1)
    ]
    order = list(settings.accounts)
    transactions.sort(key=lambda t: (t.date, order.index(t.account), t.description, t.cents, t.id))
    return transactions, list(unreadable.values())
