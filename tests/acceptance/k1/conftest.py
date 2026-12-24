"""A made-up household for the K1 tests. See README.md for the hand-calculated totals."""

import subprocess
import sys
from decimal import Decimal

import pytest
from openpyxl import load_workbook

SETTINGS = """\
history_start: 2026-06-01
closing_day: 10
accounts:
  - name: Checking
    format: example-bank
  - name: Credit card
    format: sample-credit-card
formats:
  example-bank:
    date: {column: Date, style: "%m/%d/%Y"}
    description: Description
    amount: Amount
    money_out: negative
  sample-credit-card:
    date: {column: Posted, style: "%Y-%m-%d"}
    description: Merchant
    amount: Charge
    money_out: positive
"""

CHECKING_JUNE = """\
Date,Description,Amount
06/01/2026,EXAMPLE EMPLOYER PAY,3000.00
06/02/2026,RIVER APARTMENTS,-1000.00
06/05/2026,CORNER MARKET,-80.10
06/12/2026,CORNER MARKET,-40.20
06/20/2026,SAMPLE CARD PAYMENT,-200.00
06/25/2026,CITY POWER,-60.00
"""

CARD_JUNE = """\
Posted,Merchant,Charge
2026-06-03,CORNER MARKET,50.00
2026-06-08,NOODLE HOUSE,25.00
2026-06-08,NOODLE HOUSE,25.00
2026-06-15,BOOK NOOK,30.00
2026-06-18,BOOK NOOK,-10.00
2026-06-21,PAYMENT THANK YOU,-200.00
"""

CATEGORIES = [
    ("Pay", "Income", "Income"),
    ("Rent", "Home", "Expense"),
    ("Utilities", "Home", "Expense"),
    ("Groceries", "Food", "Expense"),
    ("Dining", "Food", "Expense"),
    ("Fun", "Extras", "Expense"),
    ("Credit card payment", "Transfers", "Transfer"),
]
RULES = [
    ("EXAMPLE EMPLOYER", "Pay"),
    ("RIVER APARTMENTS", "Rent"),
    ("CITY POWER", "Utilities"),
    ("CORNER MARKET", "Groceries"),
    ("NOODLE HOUSE", "Dining"),
    ("BOOK NOOK", "Fun"),
    ("SAMPLE CARD PAYMENT", "Credit card payment"),
    ("PAYMENT THANK YOU", "Credit card payment"),
]
BUDGET = [("Rent", 1000), ("Utilities", 75), ("Groceries", 200), ("Dining", 40), ("Fun", 50)]

AFTER_CLOSE = "2026-07-15"


def cents(value):
    """Turn a spreadsheet number into whole cents. A blank stays blank, never zero."""
    if value is None or value == "":
        return None
    return int((Decimal(str(value)) * 100).quantize(Decimal(1)))


class Household:
    def __init__(self, folder):
        self.folder = folder
        self.book = folder / "KitchenTable.xlsx"

    def ktf(self, *arguments):
        command = [sys.executable, "-m", "ktf", "--home", str(self.folder), *arguments]
        return subprocess.run(command, capture_output=True, text=True, check=False, timeout=60)

    def update(self, today=AFTER_CLOSE):
        result = self.ktf("update", "--today", today)
        assert result.returncode == 0, result.stderr
        return result

    def update_stops(self, today=AFTER_CLOSE):
        """Run an update that must stop, and return the message the person sees."""
        result = self.ktf("update", "--today", today)
        assert result.returncode != 0, "the update should have stopped"
        assert "usage:" not in result.stderr, result.stderr
        assert "Traceback" not in result.stderr, result.stderr
        return result.stderr

    def drop(self, account, name, text):
        folder = self.folder / "inbox" / account
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8")

    def rows(self, sheet):
        book = load_workbook(self.book, read_only=True, data_only=True)
        try:
            header, *rows = book[sheet].iter_rows(values_only=True)
            return [dict(zip(header, row)) for row in rows if any(v is not None for v in row)]
        finally:
            book.close()

    def edit(self, sheet, change):
        """Change a sheet the way a person would. `change` receives a list of row dicts."""
        book = load_workbook(self.book)
        page = book[sheet]
        header = [cell.value for cell in page[1]]
        body = page.iter_rows(min_row=2, values_only=True)
        rows = [dict(zip(header, row)) for row in body if any(v is not None for v in row)]
        rows = change(rows)
        if page.max_row > 1:
            page.delete_rows(2, page.max_row)
        for row in rows:
            assert set(row) <= set(header), f"{sheet} is missing a column: {row}"
            page.append([row.get(name) for name in header])
        book.save(self.book)

    def month(self, month="2026-06"):
        """Return {line: (budget, spent, difference)} in cents, from the Monthly sheet."""
        return {
            row["Line"]: (cents(row["Budget"]), cents(row["Spent"]), cents(row["Difference"]))
            for row in self.rows("Monthly")
            if row["Month"] == month and row["Line"] not in ("Problem", "Note")
        }

    def messages(self, kind, month="2026-06"):
        rows = self.rows("Monthly")
        return [r["Status"] for r in rows if r["Month"] == month and r["Line"] == kind]

    def total_status(self, month="2026-06"):
        rows = self.rows("Monthly")
        [status] = [r["Status"] for r in rows if r["Month"] == month and r["Line"] == "Total"]
        return status

    def bank_rows(self):
        names = ("ID", "Date", "Account", "Description", "Amount")
        return sorted(tuple(str(row[n]) for n in names) for row in self.rows("Transactions"))


@pytest.fixture
def new_home(tmp_path):
    """A household that has chosen its categories, rules, and budget, with no bank files."""
    folder = tmp_path / "Demo"
    folder.mkdir()
    (folder / "settings.yaml").write_text(SETTINGS, encoding="utf-8")
    home = Household(folder)
    home.update()
    home.edit(
        "Categories",
        lambda _: [{"Name": n, "Group": g, "Type": t} for n, g, t in CATEGORIES],
    )
    home.edit("Rules", lambda _: [{"Text": t, "Category": c} for t, c in RULES])
    home.edit(
        "Budget",
        lambda _: [
            {"Category": c, "Monthly amount": a, "Start month": "2026-06"} for c, a in BUDGET
        ],
    )
    return home


@pytest.fixture
def june(new_home):
    """The same household after importing June from both banks."""
    new_home.drop("Checking", "june.csv", CHECKING_JUNE)
    new_home.drop("Credit card", "june.csv", CARD_JUNE)
    new_home.update()
    return new_home
