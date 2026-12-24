"""Read bank files by column name, and combine them without counting anything twice."""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from ktf import money
from ktf.errors import Stop, stop_if
from ktf.settings import Settings


def key(prefix: str, *parts: object) -> str:
    """Make an ID that depends only on its parts, so that a rebuild gives the same one."""
    text = json.dumps(parts, ensure_ascii=False)
    return prefix + hashlib.sha256(text.encode()).hexdigest()[:16]


def tidy(text: str) -> str:
    """Remove control characters and repeated spaces."""
    return " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", text).split())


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


def read(content: bytes, account: str, name: str, settings: Settings) -> tuple[Row, ...]:
    layout = settings.accounts[account]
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
        for column in layout.columns:
            if header.count(column) != 1:
                found = "is missing" if column not in header else "appears twice"
                problems.append(
                    f"{where}: the column `{column}` {found}. "
                    f"The file has: {', '.join(header) or 'nothing'}."
                )
        stop_if(problems)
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
            shown = tidy(values[layout.amount])
            description = tidy(values[layout.description]) or "(no description)"
            rows.append(Row(line, date.isoformat(), description, money.parse(shown), shown))
    except csv.Error as error:
        raise Stop(f"{where} line {reader.line_num} is not valid CSV: {error}.") from None
    stop_if(problems)
    return tuple(rows)


def _open(path: Path, account: str, settings: Settings, new: bool) -> BankFile:
    content = path.read_bytes()
    rows = read(content, account, path.name, settings)
    digest = hashlib.sha256(content).hexdigest()
    return BankFile(account, path.name, digest, rows, content, path if new else None)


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
        if paths and place.name not in settings.accounts:
            problems.append(
                f"{folder.name}/{place.name} has files, but settings.yaml has no such account"
            )
            continue
        for path in paths:
            if path.is_dir() or path.suffix.lower() != ".csv":
                problems.append(f"{folder.name}/{place.name}/{path.name} is not a CSV file")
                continue
            try:
                files.append(_open(path, place.name, settings, new))
            except Stop as error:
                problems.append(str(error).removeprefix("- "))
    stop_if(problems)
    return files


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
        taken = {other.name.casefold() for other in others if other.account == file.account}
        if file.name.casefold() in taken:
            path = Path(file.name)
            name = f"{path.stem}-{file.digest[:8]}{path.suffix}"
            file = BankFile(
                file.account, name, file.digest, file.rows, file.content, file.inbox_path
            )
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
        sign = settings.accounts[file.account].sign
        here: Counter[tuple[str, str, str, int]] = Counter()
        unclear: Counter[tuple[str, str, str]] = Counter()
        for row in file.rows:
            cents = row.cents
            if cents is None:
                same = (row.date, row.description, row.text)
                unclear[same] += 1
                question = key("A", file.account, *same, unclear[same])
                cents = typed.get(question)
                if cents is None:
                    unreadable.setdefault(
                        question,
                        Unreadable(question, file.account, *same, file.name, row.line),
                    )
                    continue
            here[(file.account, row.date, row.description, cents * sign)] += 1
        most |= here
    transactions = [
        Transaction(key("T", *facts, copy), *facts)
        for facts, count in most.items()
        for copy in range(1, count + 1)
    ]
    order = list(settings.accounts)
    transactions.sort(key=lambda t: (t.date, order.index(t.account), t.description, t.cents, t.id))
    return transactions, list(unreadable.values())
