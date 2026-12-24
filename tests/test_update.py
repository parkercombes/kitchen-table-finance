"""Cases that the K1 acceptance tests leave out: interruptions, odd input, and lost files."""

import datetime as dt
import json
import os
import sqlite3
import time

import pytest
from openpyxl import load_workbook

from ktf import bankfiles, entered, money, report, update, web
from ktf.errors import Stop

SETTINGS = """\
history_start: 2026-06-01
closing_day: 10
accounts:
  - {name: Checking, format: example-bank}
formats:
  example-bank:
    date: {column: Date, style: "%m/%d/%Y"}
    description: Description
    amount: Amount
    money_out: negative
"""
HEADER = "Date,Description,Amount\n"
JUNE = HEADER + "06/02/2026,CORNER MARKET,-20.00\n06/03/2026,CITY POWER,-60.00\n"
TODAY = dt.date(2026, 7, 15)


class Home:
    def __init__(self, folder):
        self.folder = folder
        self.book = folder / "KitchenTable.xlsx"

    def update(self, today=TODAY):
        return update.run(self.folder, today)

    def drop(self, name, text):
        place = self.folder / "inbox" / "Checking"
        place.mkdir(parents=True, exist_ok=True)
        (place / name).write_text(text, encoding="utf-8")

    def rows(self, name):
        header, *rows = load_workbook(self.book)[name].iter_rows(values_only=True)
        return [dict(zip(header, row)) for row in rows]

    def add(self, sheet, **values):
        book = load_workbook(self.book)
        header = [cell.value for cell in book[sheet][1]]
        wanted = {name.replace("_", " "): value for name, value in values.items()}
        assert set(wanted) <= set(header)
        book[sheet].append([wanted.get(name) for name in header])
        book.save(self.book)

    def put(self, sheet, find, column, value):
        """Set one cell on the row that contains `find`."""
        book = load_workbook(self.book)
        header = [cell.value for cell in book[sheet][1]]
        [row] = [row for row in book[sheet].iter_rows(min_row=2) if find in [c.value for c in row]]
        row[header.index(column)].value = value
        book.save(self.book)

    def category(self, description):
        [row] = [r for r in self.rows("Transactions") if r["Description"] == description]
        return row["Category"]

    def total(self, today=TODAY, month="2026-06"):
        db = sqlite3.connect(self.folder / "ledger.sqlite")
        try:
            [found] = [m for m in report.monthly(db, today) if m.month == month]
            return found
        finally:
            db.close()


@pytest.fixture
def home(tmp_path):
    (tmp_path / "settings.yaml").write_text(SETTINGS, encoding="utf-8")
    home = Home(tmp_path)
    home.update()
    home.add("Categories", Name="Groceries", Type="Expense")
    home.add("Categories", Name="Utilities", Type="Expense")
    home.add("Rules", Text="CORNER", Category="Groceries")
    home.add("Rules", Text="CITY POWER", Category="Utilities")
    home.add("Budget", Category="Groceries", Monthly_amount=100, Start_month="2026-06")
    home.drop("june.csv", JUNE)
    home.update()
    return home


def test_the_household_starts_out_final(home):
    month = home.total()
    assert (month.total.budget, month.total.spent, month.total.status) == (10000, 8000, "Final")
    assert [line.status for line in month.lines] == ["", "No budget set"]


@pytest.mark.parametrize("stop_at", ["log", "archive", "commit", "workbook", "inbox"])
def test_an_interrupted_update_is_finished_by_the_next_one(home, monkeypatch, stop_at):
    """Whatever point it reaches, the edit and the new file are each counted once."""
    home.put("Transactions", "CITY POWER", "Notes", "Paid by phone")
    home.put("Transactions", "CITY POWER", "Category", "Groceries")
    home.add("Categories", Name="Fun", Type="Expense")
    home.drop("more.csv", HEADER + "06/09/2026,CORNER MARKET,-5.00\n")
    real_write, real_append = entered.write_safely, entered.append

    def crash(*_):
        raise KeyboardInterrupt

    def write(path, content):
        spot = {"archive": "archive", "KitchenTable.xlsx": "workbook"}
        for part, name in spot.items():
            if stop_at == name and part in path.relative_to(home.folder).parts:
                crash()
        real_write(path, content)

    with monkeypatch.context() as patch:
        patch.setattr(update.entered, "write_safely", write)
        if stop_at == "log":
            patch.setattr(update.entered, "append", lambda *a: (real_append(*a), crash()))
        if stop_at == "inbox":
            patch.setattr(update.os, "unlink", crash)
        if stop_at == "commit":
            real_scan = bankfiles.choose_new
            patch.setattr(update.bankfiles, "choose_new", lambda *a: _then(real_scan(*a)))

            def _then(files):
                patch.setattr(update.entered, "write_safely", _after(files))
                return files

            def _after(files):
                def inner(path, content):
                    real_write(path, content)
                    if "archive" in path.relative_to(home.folder).parts:
                        crash()

                return inner

        with pytest.raises(KeyboardInterrupt):
            home.update()

    home.update()
    home.update()
    assert home.category("CITY POWER") == "Groceries"
    [power] = [r for r in home.rows("Transactions") if r["Description"] == "CITY POWER"]
    assert power["Notes"] == "Paid by phone"
    assert [row["Name"] for row in home.rows("Categories")] == ["Groceries", "Utilities", "Fun"]
    assert home.total().total.spent == 8500
    assert not list((home.folder / "inbox" / "Checking").glob("*.csv"))
    assert len(list((home.folder / "archive" / "Checking").glob("*.csv"))) == 2


def test_only_one_update_runs_at_a_time(home):
    other = sqlite3.connect(home.folder / "ledger.sqlite", isolation_level=None)
    other.execute("BEGIN IMMEDIATE")
    try:
        with pytest.raises(Stop, match="in use"):
            home.update()
    finally:
        other.close()


def test_a_stopped_update_changes_no_files_and_is_recorded(home):
    before = {
        p: p.read_bytes() for p in home.folder.rglob("*") if p.is_file() and p.suffix != ".sqlite"
    }
    home.drop("bad.csv", "Date,Text,Amount\n06/02/2026,CORNER MARKET,-1.00\n")
    with pytest.raises(Stop, match="Description"):
        home.update()
    (home.folder / "inbox" / "Checking" / "bad.csv").unlink()
    after = {
        p: p.read_bytes() for p in home.folder.rglob("*") if p.is_file() and p.suffix != ".sqlite"
    }
    assert before == after
    db = sqlite3.connect(home.folder / "ledger.sqlite")
    status, message = db.execute("SELECT status, message FROM job_runs ORDER BY id DESC").fetchone()
    db.close()
    assert status == "stopped" and "Description" in message


@pytest.mark.parametrize("lost", ["archive/Checking/june.csv", "edits.jsonl"])
def test_a_lost_private_file_stops_the_update(home, lost):
    (home.folder / lost).unlink()
    with pytest.raises(Stop, match="Restore it"):
        home.update()


def test_a_shortened_edit_log_stops_the_update(home):
    log = home.folder / "edits.jsonl"
    log.write_text("\n".join(log.read_text().splitlines()[:-1]) + "\n")
    with pytest.raises(Stop, match="shorter"):
        home.update()


def test_a_damaged_database_can_be_deleted_and_rebuilt(home):
    path = home.folder / "ledger.sqlite"
    path.write_bytes(b"not a database, but long enough to look like one" * 40)
    with pytest.raises(Stop, match="Delete it"):
        home.update()
    path.unlink()
    home.put("Transactions", "CITY POWER", "Notes", "Typed before the rebuild")
    home.update()
    [power] = [r for r in home.rows("Transactions") if r["Description"] == "CITY POWER"]
    assert power["Notes"] == "Typed before the rebuild"


def test_clearing_a_category_goes_back_to_the_rule(home):
    home.put("Transactions", "CITY POWER", "Category", "Groceries")
    home.update()
    assert home.category("CITY POWER") == "Groceries"
    home.put("Transactions", "CITY POWER", "Category", None)
    home.update()
    assert home.category("CITY POWER") == "Utilities"


def test_the_longest_rule_wins_and_a_tie_is_asked_about(home):
    home.add("Rules", Text="corner market", Category="Utilities")
    home.update()
    assert home.category("CORNER MARKET") == "Utilities"
    home.add("Rules", Text="ORNER MARKET ", Category="Groceries")
    home.add("Rules", Text="CITY POWEr", Category="Groceries")
    with pytest.raises(Stop, match="listed twice"):
        home.update()


def test_two_equal_rules_that_disagree_are_asked_about(home):
    home.add("Rules", Text="MARKET", Category="Utilities")
    home.update()
    assert home.category("CORNER MARKET") is None
    [question] = home.rows("Review")
    assert "Two of your rules disagree" in question["Suggestion"]
    assert home.total().total.spent is None


def test_a_rename_reaches_rules_budgets_and_choices_even_if_the_database_is_lost(home):
    home.put("Transactions", "CITY POWER", "Category", "Groceries")
    home.update()
    home.put("Categories", "Groceries", "Name", "Food")
    (home.folder / "ledger.sqlite").unlink()
    home.update()
    assert home.category("CITY POWER") == home.category("CORNER MARKET") == "Food"
    assert [row["Category"] for row in home.rows("Budget")] == ["Food"]


def test_swapping_two_category_names_moves_nothing(home):
    home.put("Categories", "Groceries", "Name", "Swap")
    home.put("Categories", "Utilities", "Name", "Groceries")
    home.put("Categories", "Swap", "Name", "Utilities")
    home.update()
    assert home.category("CITY POWER") == "Groceries"
    assert home.category("CORNER MARKET") == "Utilities"
    assert home.rows("Budget")[0]["Category"] == "Utilities"


def test_a_category_in_use_cannot_be_removed(home):
    book = load_workbook(home.book)
    book["Categories"].delete_rows(2)
    book.save(home.book)
    with pytest.raises(Stop, match="not on the Categories sheet"):
        home.update()


@pytest.mark.parametrize(
    ("sheet", "values", "message"),
    [
        ("Categories", {"Name": "Fun", "Type": "Sometimes"}, "needs a type"),
        ("Categories", {"Name": "Total", "Type": "Expense"}, "used by the report"),
        ("Categories", {"ID": "C99", "Name": "Fun", "Type": "Expense"}, "leave the ID blank"),
        ("Budget", {"Category": "Utilities", "Monthly_amount": "lots"}, "cannot be read"),
        ("Budget", {"Category": "Nope", "Monthly_amount": 5, "Start_month": "2026-06"}, "Nope"),
        ("Rules", {"Text": "X", "Category": None}, "a blank"),
        ("Expected bills", {"Name": "Water"}, "no text to match"),
        ("Transactions", {"Description": "TYPED IN BY HAND"}, "not written by ktf"),
        ("Review", {"Answer": "Groceries"}, "out of date"),
    ],
)
def test_an_unclear_row_stops_with_a_message(home, sheet, values, message):
    home.add(sheet, **values)
    with pytest.raises(Stop, match=message):
        home.update()


def test_a_month_may_be_a_date_and_months_due_may_be_a_list(home):
    home.add("Budget", Category="Utilities", Monthly_amount=70, Start_month=dt.date(2026, 6, 1))
    home.add(
        "Expected bills", Name="Car", Text_to_match="ROAD COVER", Usual_amount=300,
        Months_due="1, 7", Start_month="2026-01",
    )  # fmt: skip
    home.update()
    assert home.rows("Budget")[1]["Start month"] == "2026-06"
    assert home.rows("Expected bills")[0]["Months due"] == "1, 7"
    assert home.total().notes == []  # June is not a month when it is due
    home.drop("july.csv", HEADER + "07/03/2026,CITY POWER,-60.00\n")
    home.update()
    assert "300.00" in home.total(dt.date(2026, 8, 20), "2026-07").notes[0]


def test_bank_text_never_becomes_a_formula(home):
    home.drop("odd.csv", HEADER + '06/08/2026,"=1+1",-1.00\n')
    home.update()
    home.update()
    cells = [cell for row in load_workbook(home.book)["Transactions"].iter_rows() for cell in row]
    assert [cell.data_type for cell in cells if cell.value == "=1+1"] == ["s"]


def test_a_later_corrected_file_does_not_count_a_typed_amount_twice(home):
    home.drop("bad.csv", HEADER + "06/08/2026,CORNER SHOP,-1O.00\n")
    home.update()
    assert home.total().problem.startswith("1 amount cannot be read")
    home.put("Review", home.rows("Review")[0]["ID"], "Answer", "-10.00")
    home.update()
    home.drop("good.csv", HEADER + "06/08/2026,CORNER SHOP,-10.00\n")
    home.update()
    assert home.total().total.spent == 9000


def test_an_answer_covers_only_the_transactions_in_the_question(home):
    home.drop("a.csv", HEADER + "06/08/2026,TOY SHOP,-1.00\n06/09/2026,TOY SHOP,-1.00\n")
    home.update()
    home.put("Review", home.rows("Review")[0]["ID"], "Answer", "groceries")
    home.update()
    assert home.rows("Review") == []
    home.drop("b.csv", HEADER + "06/10/2026,TOY SHOP,-1.00\n")
    home.update()
    assert "1 transaction" in home.rows("Review")[0]["Question"]


def test_the_page_escapes_bank_and_category_text(home):
    home.put("Categories", "Groceries", "Name", "<script>alert(1)</script>")
    home.update()
    shown = web.page(home.folder, TODAY)
    assert "<script>" not in shown and "&lt;script&gt;" in shown


def test_the_page_needs_an_update_first(tmp_path):
    with pytest.raises(Stop, match="ktf update"):
        web.page(tmp_path, TODAY)
    assert not (tmp_path / "ledger.sqlite").exists()


@pytest.mark.parametrize(
    ("text", "cents"),
    [
        ("-1,234.50", -123450), ("$12.00", 1200), ("(5.25)", -525), ("0.29", 29), ("7", 700),
        ("", None), ("1O.00", None), ("1.234,50", None), ("12.345", None), ("nan", None),
    ],
)  # fmt: skip
def test_amounts_are_read_exactly_or_not_at_all(text, cents):
    assert money.parse(text) == cents


def test_edits_are_kept_as_one_line_per_update(home):
    lines = (home.folder / "edits.jsonl").read_text().splitlines()
    assert [sorted(json.loads(line)) for line in lines] == [["at", "edits"]]
    size = os.path.getsize(home.folder / "edits.jsonl")
    home.update()
    assert os.path.getsize(home.folder / "edits.jsonl") == size


def test_years_of_history_stay_quick(home):
    """A slow update would tempt people to skip it. Ten years should take seconds."""
    lines = [
        f"{month:02}/{day % 28 + 1:02}/{year},CORNER MARKET {day},-{day}.00"
        for year in range(2016, 2026)
        for month in range(1, 13)
        for day in range(1, 101)
    ]
    home.drop("old.csv", HEADER + "\n".join(lines) + "\n")
    started = time.monotonic()
    home.update()
    assert time.monotonic() - started < 30
    assert home.total().total.spent == 8000  # older months stay out of June
