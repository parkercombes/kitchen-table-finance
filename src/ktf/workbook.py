"""Write `KitchenTable.xlsx`, and read it back by sheet and column name."""

from __future__ import annotations

import datetime as dt
import io
import re
import sqlite3
import zipfile

from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet

from ktf.errors import Stop
from ktf.ledger import sheet_rows
from ktf.report import Month

# Each sheet's columns and widths. A star marks a column that a person may change.
SHEETS = {
    "Monthly": {
        "Month": 10, "Line": 24, "Budget": 13, "Spent": 13, "Difference": 13, "Status": 80,
    },
    "Review": {"Question": 80, "Suggestion": 60, "Answer*": 22, "ID": 20},
    "Transactions": {
        "Date": 12, "Account": 18, "Description": 44, "Amount": 13, "Category*": 22,
        "Notes*": 32, "ID": 20,
    },
    "Budget": {"Category*": 24, "Monthly amount*": 17, "Start month*": 13},
    "Expected bills": {
        "Name*": 24, "Text to match*": 30, "Usual amount*": 15, "Months due*": 16,
        "Start month*": 13, "End month*": 13,
    },
    "Categories": {"ID": 8, "Name*": 24, "Group*": 20, "Type*": 12},
    "Rules": {"Text*": 40, "Category*": 24},
}  # fmt: skip
MONEY = {"Budget", "Spent", "Amount", "Monthly amount", "Usual amount"}
TEXT = {"Month", "Start month", "End month", "Months due", "ID", "Answer"}
STAMP = "ktf update "


def _add(sheet: Worksheet, columns: list[str], values: list[object]) -> None:
    row = sheet.max_row + 1
    for number, (column, value) in enumerate(zip(columns, values), 1):
        if value is None:
            continue
        cell = sheet.cell(row, number)
        if isinstance(value, str):
            cell.value = ILLEGAL_CHARACTERS_RE.sub(" ", value)
            cell.data_type = "s"  # bank text that starts with "=" must never become a formula
        else:
            cell.value = value
        if column in MONEY:
            cell.number_format = "#,##0.00"
        elif column == "Difference":
            cell.number_format = "+#,##0.00;-#,##0.00;0.00"
        elif column == "Date":
            cell.number_format = "yyyy-mm-dd"
        elif column in ("Question", "Suggestion", "Status"):
            cell.alignment = Alignment(wrap_text=True, vertical="top")


def _dollars(cents: int | None) -> float | None:
    return None if cents is None else cents / 100


def _content(db: sqlite3.Connection, months: list[Month]) -> dict[str, list[list[object]]]:
    names = dict(db.execute("SELECT id, name FROM categories"))
    monthly: list[list[object]] = []
    for month in months:
        for line in [*month.lines, month.total]:
            amounts = map(_dollars, (line.budget, line.spent, line.difference))
            monthly.append([month.month, line.name, *amounts, line.status or None])
        if month.problem:
            monthly.append([month.month, "Problem", None, None, None, month.problem])
        monthly += [[month.month, "Note", None, None, None, note] for note in month.notes]
    return {
        "Monthly": monthly,
        "Review": [
            [question, suggestion, None, id]
            for id, question, suggestion in db.execute(
                "SELECT id, question, suggestion FROM review_items ORDER BY rowid"
            )
        ],
        "Transactions": [
            [
                dt.date.fromisoformat(row["date"]),
                row["account"],
                row["description"],
                _dollars(row["cents"]),
                row["category"],
                row["notes"],
                row["id"],
            ]
            for row in sheet_rows(db)
        ],
        "Budget": [
            [names[category], _dollars(cents), start]
            for category, cents, start in db.execute(
                "SELECT category, cents, start FROM budget_targets ORDER BY rowid"
            )
        ],
        "Expected bills": [
            [name, text, _dollars(cents), months.strip('[]"'), start, end]
            for name, text, cents, months, start, end in db.execute(
                "SELECT name, text, cents, months, start, end FROM expected_bills ORDER BY position"
            )
        ],
        "Categories": [
            list(row)
            for row in db.execute(
                "SELECT id, name, group_name, type FROM categories ORDER BY position"
            )
        ],
        "Rules": [
            [text, names[category]]
            for text, category in db.execute(
                "SELECT text, category FROM category_rules ORDER BY rowid"
            )
        ],
    }


def write(db: sqlite3.Connection, months: list[Month], number: int) -> bytes:
    book = Workbook()
    book.remove(book.active)
    book.properties.keywords = f"{STAMP}{number}"
    content = _content(db, months)
    for name, widths in SHEETS.items():
        sheet = book.create_sheet(name)
        columns = [column.rstrip("*") for column in widths]
        sheet.append(columns)
        for position, (column, width) in enumerate(widths.items(), 1):
            letter = get_column_letter(position)
            head = sheet.cell(1, position)
            yours = column.endswith("*")
            head.font = Font(bold=True, color="FFFFFF")
            head.fill = PatternFill("solid", fgColor="2F6B4F" if yours else "6B7280")
            sheet.column_dimensions[letter].width = width
            if columns[position - 1] in TEXT:
                sheet.column_dimensions[letter].number_format = "@"
        for values in content[name]:
            _add(sheet, columns, values)
        if name == "Monthly":
            for row in sheet.iter_rows(min_row=2):
                if row[1].value == "Total":
                    for cell in row:
                        cell.font = Font(bold=True)
        if "Category*" in widths or name == "Categories":
            source = (
                '"Expense,Income,Transfer"' if name == "Categories" else "Categories!$B$2:$B$500"
            )
            wanted = "Type" if name == "Categories" else "Category"
            letter = get_column_letter(columns.index(wanted) + 1)
            choices = DataValidation(type="list", formula1=source, allow_blank=True)
            choices.showErrorMessage = False
            sheet.add_data_validation(choices)
            choices.add(f"{letter}2:{letter}{max(sheet.max_row, 1) + 500}")
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = f"A1:{get_column_letter(len(columns))}{sheet.max_row}"
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def read(content: bytes) -> tuple[dict[str, list[dict]], int | None, list[str]]:
    """Return each sheet's rows, the update that wrote the file, and any sheets a person added.

    Each row also holds its row number under "row".
    """
    try:
        book = load_workbook(io.BytesIO(content), data_only=True)
    except (InvalidFileException, zipfile.BadZipFile, KeyError, ValueError, OSError) as error:
        raise Stop(
            f"KitchenTable.xlsx cannot be read ({error}). Restore a copy from backups/."
        ) from None
    sheets: dict[str, list[dict]] = {}
    for name, widths in SHEETS.items():
        if name == "Monthly":
            continue
        if name not in book.sheetnames:
            raise Stop(f"The {name} sheet is missing. Restore a copy from backups/.")
        rows = book[name].iter_rows(values_only=True)
        header = [str(cell).strip() if cell is not None else "" for cell in next(rows, [])]
        for column in (column.rstrip("*") for column in widths):
            if header.count(column) != 1:
                state = "is missing" if column not in header else "appears twice"
                raise Stop(f"The {name} sheet's column `{column}` {state}. Put it back.")
        sheets[name] = [
            {**dict(zip(header, row)), "row": number}
            for number, row in enumerate(rows, 2)
            if any(str(cell).strip() for cell in row if cell is not None)
        ]
    stamp = re.fullmatch(STAMP + r"(\d+)", book.properties.keywords or "")
    added = [name for name in book.sheetnames if name not in SHEETS]
    return sheets, int(stamp[1]) if stamp else None, added
