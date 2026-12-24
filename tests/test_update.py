"""Cases that the K1 acceptance tests leave out: interruptions, odd input, and lost files."""

import datetime as dt
import json
import sqlite3
import time

import pytest
from openpyxl import load_workbook

from ktf import bankfiles, cli, entered, money, report, update, web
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
    assert [json.loads(line)["update"] for line in lines] == [1, 2]
    assert [json.loads(line)["files"] for line in lines] == [
        {},
        {"Checking/june.csv": "example-bank"},
    ]
    home.update()
    more = (home.folder / "edits.jsonl").read_text().splitlines()
    assert more[:-1] == lines  # earlier lines never change
    assert json.loads(more[-1])["edits"] == []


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


# The cases below were found by an independent review of the first version.


def test_an_older_spreadsheet_cannot_undo_later_edits(home):
    copy = home.book.read_bytes()
    home.put("Transactions", "CITY POWER", "Category", "Groceries")
    home.update()
    home.put("Budget", "Groceries", "Monthly amount", 250)
    home.update()
    home.book.write_bytes(copy)
    with pytest.raises(Stop, match="older copy"):
        home.update()
    home.book.unlink()  # the way out that the message gives
    home.update()
    assert home.category("CITY POWER") == "Groceries"
    assert home.total().total.budget == 25000


def test_an_older_spreadsheet_is_noticed_even_without_the_database(home):
    copy = home.book.read_bytes()
    home.put("Budget", "Groceries", "Monthly amount", 250)
    home.update()
    home.book.write_bytes(copy)
    (home.folder / "ledger.sqlite").unlink()
    with pytest.raises(Stop, match="older copy"):
        home.update()


def test_the_newest_backup_can_be_put_back(home):
    home.put("Transactions", "CITY POWER", "Notes", "Kept")
    home.update()
    newest = max((home.folder / "backups").iterdir(), key=lambda path: path.stat().st_mtime_ns)
    home.book.write_bytes(newest.read_bytes())
    assert "newer copy is not included" in " ".join(home.update().warnings)
    [power] = [r for r in home.rows("Transactions") if r["Description"] == "CITY POWER"]
    assert power["Notes"] == "Kept"


def test_an_edit_made_after_an_interrupted_update_is_not_ignored(home, monkeypatch):
    home.put("Transactions", "CITY POWER", "Notes", "First")
    real = entered.write_safely

    def full(path, content):
        if path == home.book:
            raise OSError(28, "No space left on device")
        real(path, content)

    with monkeypatch.context() as patch:
        patch.setattr(update.entered, "write_safely", full)
        with pytest.raises(OSError, match="No space"):
            home.update()
    home.put("Transactions", "CITY POWER", "Notes", None)
    with pytest.raises(Stop, match="older copy"):
        home.update()


def test_a_typed_amount_can_be_corrected_and_cleared(home):
    home.drop("bad.csv", HEADER + "06/08/2026,CORNER SHOP,-1O.00\n")
    home.update()
    question = home.rows("Review")[0]["ID"]
    home.put("Review", question, "Answer", "-100.00")
    home.update()
    assert home.total().total.spent == 18000
    home.put("Transactions", "CORNER SHOP", "Category", "Utilities")
    home.put("Transactions", "CORNER SHOP", "Notes", "Milk")
    home.update()
    home.put("Answers", question, "Answer", -10)
    home.update()
    assert home.total().total.spent == 9000
    [shop] = [r for r in home.rows("Transactions") if r["Description"] == "CORNER SHOP"]
    assert (shop["Category"], shop["Notes"], shop["Amount"]) == ("Utilities", "Milk", -10)
    home.put("Answers", question, "Answer", None)
    home.update()
    assert home.total().total.spent is None
    assert [row["ID"] for row in home.rows("Review")] == [question]


def test_a_no_activity_answer_can_be_withdrawn(home):
    later = dt.date(2026, 8, 15)
    home.update(later)
    question = home.rows("Review")[0]["ID"]
    home.put("Review", question, "Answer", "no activity")
    home.update(later)
    assert home.total(later, "2026-07").total.status == "Final"
    home.put("Answers", question, "Answer", None)
    home.update(later)
    assert home.total(later, "2026-07").total.spent is None


def settings(home, old, new):
    path = home.folder / "settings.yaml"
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


@pytest.mark.parametrize(("old", "new"), [("negative", "positive"), ("%m/%d/%Y", "%d/%m/%Y")])
def test_a_settings_change_cannot_rewrite_the_past(home, old, new):
    settings(home, old, new)
    with pytest.raises(Stop, match="settings.yaml was probably changed"):
        home.update()


def test_a_wrong_first_setting_can_be_fixed_by_starting_again(home):
    home.put("Transactions", "CITY POWER", "Notes", "Belongs to the wrong version")
    home.update()
    settings(home, "negative", "positive")
    home.book.unlink()
    (home.folder / "ledger.sqlite").unlink()
    result = home.update()
    assert "CITY POWER" in result.warnings[0]
    assert home.total().total.spent == -8000
    home.update()
    settings(home, "positive", "negative")  # the first setting was right after all
    home.book.unlink()
    (home.folder / "ledger.sqlite").unlink()
    assert home.update().warnings == []
    assert [r["Notes"] for r in home.rows("Transactions") if r["Description"] == "CITY POWER"] == [
        "Belongs to the wrong version"
    ]


def test_a_bank_can_change_its_columns(home):
    home.drop("july.csv", "Date,Description,Amt\n07/03/2026,CORNER MARKET,-7.00\n")
    with pytest.raises(Stop, match="add a second format"):
        home.update()
    settings(home, "format: example-bank}", "format: [example-bank, newer]}")
    with open(home.folder / "settings.yaml", "a", encoding="utf-8") as file:
        file.write(
            "  newer:\n    date: {column: Date, style: '%m/%d/%Y'}\n"
            "    description: Description\n    amount: Amt\n    money_out: negative\n"
        )
    home.update()
    assert home.total().total.spent == 8000
    assert home.total(month="2026-07").total.spent == 700


def test_pending_rows_are_left_out(home):
    text = "Date,Description,Amount,Status\n07/01/2026,CORNER MARKET,-50.00,PENDING\n"
    home.drop("july.csv", text + "07/02/2026,CORNER MARKET,-52.00,Posted\n")
    settings(home, "format: example-bank}", "format: [example-bank]}")
    with open(home.folder / "settings.yaml", "a", encoding="utf-8") as file:
        file.write("    leave_out: {column: Status, values: [Pending]}\n")
    with pytest.raises(Stop, match="Status"):  # the archived file has no such column
        home.update()
    settings(home, "    leave_out: {column: Status, values: [Pending]}\n", "")
    settings(home, "[example-bank]", "[example-bank, status]")
    with open(home.folder / "settings.yaml", "a", encoding="utf-8") as file:
        file.write(
            "  status:\n    date: {column: Date, style: '%m/%d/%Y'}\n"
            "    description: Description\n    amount: Amount\n    money_out: negative\n"
            "    leave_out: {column: Status, values: [Pending]}\n"
        )
    home.update()
    assert home.total(month="2026-07").total.spent == 5200


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        (
            "money_out: negative",
            "money_out: negative\n    pending: Status",
            "unknown setting `pending`",
        ),
        ("2026-06-01", "2026-06-10", "first day of a month"),
        ("name: Checking", "name: 'Joint  Checking'", "plainer text"),
    ],
)
def test_an_unclear_setting_stops_the_update(home, old, new, message):
    settings(home, old, new)
    with pytest.raises(Stop, match=message):
        home.update()


def test_swapped_category_names_with_other_changes_are_not_guessed_at(home):
    home.add("Budget", Category="Utilities", Monthly_amount=70, Start_month="2026-06")
    home.update()
    home.put("Categories", "Groceries", "Name", "Swap")
    home.put("Categories", "Utilities", "Name", "Groceries")
    home.put("Categories", "Swap", "Name", "Utilities")
    home.put("Budget", "Groceries", "Monthly amount", 120)
    with pytest.raises(Stop, match="name of a different category"):
        home.update()


def test_text_that_a_spreadsheet_cannot_hold_is_cleaned(home):
    home.drop("odd.csv", HEADER + "06/08/2026,CORNER \uffff\ufffe SHOP,-1.00\n")
    home.update()
    home.update()
    assert home.category("CORNER SHOP") == "Groceries"


def test_impossible_dates_and_amounts_are_caught(home):
    home.drop("odd.csv", HEADER + "12/31/9999,CORNER SHOP,-1.00\n")
    with pytest.raises(Stop, match="cannot be right"):
        home.update()
    home.drop("odd.csv", HEADER + "06/08/2026,CORNER SHOP,99999999999999999999.00\n")
    home.update()
    assert home.total().problem.startswith("1 amount cannot be read")


def test_a_same_named_file_in_another_accent_encoding_is_kept_beside_the_first(home):
    home.drop("relev\u00e9.csv", HEADER + "06/08/2026,CORNER SHOP,-1.00\n")
    home.update()
    home.drop("releve\u0301.csv", HEADER + "06/09/2026,CORNER SHOP,-2.00\n")
    home.update()
    home.update()
    assert home.total().total.spent == 8300


def test_private_files_can_be_read_only_by_their_owner(home):
    home.update()
    made = [path for path in home.folder.rglob("*") if path.is_file()]
    loose = [p.name for p in made if p.stat().st_mode & 0o077 and p.name != "settings.yaml"]
    assert loose == []


def test_withheld_months_mark_each_line(home):
    home.drop("odd.csv", HEADER + "06/08/2026,TOY SHOP,-500.00\n")
    home.update()
    assert all(line.status.startswith("Incomplete.") for line in home.total().lines)


def test_a_failing_disk_gives_a_message(home, capsys):
    (home.folder / "settings.yaml").chmod(0)
    try:
        assert cli.main(["--home", str(home.folder), "update"]) == 1
    finally:
        (home.folder / "settings.yaml").chmod(0o600)
    assert "Permission denied" in capsys.readouterr().err


# The cases below come from the review of those fixes.


def start_again(home):
    home.book.unlink()
    (home.folder / "ledger.sqlite").unlink()
    return home.update()


def test_a_copy_from_before_starting_again_is_still_older(home):
    home.update()
    home.update()
    copy = home.book.read_bytes()
    start_again(home)
    home.put("Budget", "Groceries", "Monthly amount", 250)
    home.update()
    home.book.write_bytes(copy)
    with pytest.raises(Stop, match="older copy"):
        home.update()


def test_a_missing_file_brings_its_edits_back_when_it_returns(home):
    text = HEADER + "06/09/2026,TOY SHOP,-20.00\n"
    home.drop("toys.csv", text)
    home.update()
    home.put("Transactions", "TOY SHOP", "Category", "Groceries")
    home.update()
    (home.folder / "archive" / "Checking" / "toys.csv").unlink()
    assert "2026-06-09 TOY SHOP" in " ".join(start_again(home).warnings)
    home.drop("toys.csv", text)
    home.update()
    assert home.category("TOY SHOP") == "Groceries"


@pytest.mark.parametrize("value", ["Yes", "1"])
def test_leave_out_values_must_be_text(home, value):
    old = "money_out: negative"
    settings(home, old, f"{old}\n    leave_out: {{column: Pending, values: [{value}]}}")
    with pytest.raises(Stop, match="put quotes"):
        home.update()


def typed_amounts(home, *amounts):
    """Import unreadable rows for one shop and day, and answer each with an amount."""
    texts = ["-1O.00", "-2O.00"][: len(amounts)]
    home.drop("bad.csv", HEADER + "".join(f"06/08/2026,CORNER SHOP,{t}\n" for t in texts))
    home.update()
    ids = [row["ID"] for row in home.rows("Review")]
    for id, amount in zip(ids, amounts):
        home.put("Review", id, "Answer", amount)
    home.update()
    return ids


def shops(home):
    rows = [row for row in home.rows("Transactions") if row["Description"] == "CORNER SHOP"]
    return {row["Amount"]: (row["Category"], row["Notes"]) for row in rows}


def mark(home, amount, category, note):
    """Edit the row that has this amount, since these rows share a description."""
    book = load_workbook(home.book)
    sheet = book["Transactions"]
    columns = {cell.value: cell.column for cell in sheet[1]}
    for row in range(2, sheet.max_row + 1):
        if sheet.cell(row, columns["Amount"]).value == amount:
            sheet.cell(row, columns["Category"]).value = category
            sheet.cell(row, columns["Notes"]).value = note
    book.save(home.book)


def test_a_correction_keeps_its_category_when_the_bank_already_sent_the_amount(home):
    [question] = typed_amounts(home, -100)
    mark(home, -100, "Utilities", "Mine")
    home.update()
    home.drop("fixed.csv", HEADER + "06/08/2026,CORNER SHOP,-10.00\n")
    home.update()
    home.put("Answers", question, "Answer", -10)
    home.update()
    assert shops(home) == {-10: ("Utilities", "Mine")}


def test_two_corrections_keep_their_own_notes(home):
    first, second = typed_amounts(home, -10, -20)
    if shops(home).keys() != {-10, -20}:
        raise AssertionError(shops(home))
    mark(home, -10, "Utilities", "First")
    mark(home, -20, "Groceries", "Second")
    home.update()
    home.put("Answers", first, "Answer", -20)
    home.put("Answers", second, "Answer", -30)
    home.update()
    assert shops(home) == {-20: ("Utilities", "First"), -30: ("Groceries", "Second")}


def test_a_cleared_answer_gives_its_note_back_when_answered_again(home):
    [question] = typed_amounts(home, -10)
    mark(home, -10, "Utilities", "Mine")
    home.update()
    home.put("Answers", question, "Answer", None)
    home.update()
    assert shops(home) == {}
    home.put("Review", question, "Answer", -15)
    home.update()
    assert shops(home) == {-15: ("Utilities", "Mine")}


def test_a_cleared_category_does_not_come_back_from_the_question(home):
    typed_amounts(home, -10)
    mark(home, -10, "Utilities", "Mine")
    home.drop("fixed.csv", HEADER + "06/08/2026,CORNER SHOP,-10.00\n")
    home.update()
    mark(home, -10, None, None)
    home.update()
    home.update()
    assert shops(home) == {-10: ("Groceries", None)}  # the rule decides again


def test_a_bank_can_change_how_it_writes_dates(home):
    settings(home, "format: example-bank}", "format: [example-bank, newer]}")
    with open(home.folder / "settings.yaml", "a", encoding="utf-8") as file:
        file.write(
            "  newer:\n    date: {column: Date, style: '%d/%m/%Y'}\n"
            "    description: Description\n    amount: Amount\n    money_out: negative\n"
        )
    home.drop("unclear.csv", HEADER + "02/07/2026,CORNER MARKET,-7.00\n")
    with pytest.raises(Stop, match="after the 12th"):
        home.update()
    home.drop(
        "unclear.csv",
        HEADER + "02/07/2026,CORNER MARKET,-7.00\n20/07/2026,CORNER MARKET,-1.00\n",
    )
    home.update()  # june.csv has no day after the 12th either, but it is read as before
    assert home.total(month="2026-07").total.spent == 800
    start_again(home)
    assert home.total().total.spent == 8000


def test_a_renamed_status_column_is_noticed(home):
    settings(home, "format: example-bank}", "format: [example-bank, status]}")
    with open(home.folder / "settings.yaml", "a", encoding="utf-8") as file:
        file.write(
            "  status:\n    date: {column: Date, style: '%m/%d/%Y'}\n"
            "    description: Description\n    amount: Amount\n    money_out: negative\n"
            "    leave_out: {column: Status, values: ['Pending']}\n"
        )
    text = "Date,Description,Amount,State\n07/01/2026,CORNER MARKET,-50.00,Pending\n"
    home.drop("july.csv", text)
    with pytest.raises(Stop, match="leave_out: none"):
        home.update()
    home.drop("july.csv", text.replace("Pending", "Posted"))
    settings(
        home, "money_out: negative\n  status", "money_out: negative\n    leave_out: none\n  status"
    )
    home.update()
    assert home.total(month="2026-07").total.spent == 5000


def test_a_category_used_only_by_a_missing_transaction_can_be_removed(home):
    home.drop("toys.csv", HEADER + "06/09/2026,TOY SHOP,-20.00\n")
    home.add("Categories", Name="Fun", Type="Expense")
    home.update()
    home.put("Transactions", "TOY SHOP", "Category", "Fun")
    home.update()
    (home.folder / "archive" / "Checking" / "toys.csv").unlink()
    start_again(home)
    book = load_workbook(home.book)
    sheet = book["Categories"]
    [row] = [cell.row for column in sheet.columns for cell in column if cell.value == "Fun"]
    sheet.delete_rows(row)
    book.save(home.book)
    home.update()
    home.drop("toys.csv", HEADER + "06/09/2026,TOY SHOP,-20.00\n")
    home.update()
    assert home.category("TOY SHOP") is None


# The cases below come from a review by another company's model.


def test_a_typed_amount_that_the_bank_later_corrects_is_questioned(home):
    [question] = typed_amounts(home, -10)
    home.drop("good.csv", HEADER + "06/08/2026,CORNER SHOP,-12.00\n")
    home.update()
    month = home.total()
    assert (month.total.spent, month.total.status) == (None, "Withheld")
    assert "counted twice" in month.problem
    [row] = home.rows("Review")
    assert "-10.00" in row["Question"]
    assert "-12.00" in row["Question"]
    home.put("Answers", question, "Answer", -12)
    home.update()
    assert home.rows("Review") == []
    assert (home.total().total.spent, home.total().total.status) == (9200, "Final")


def test_two_real_purchases_can_be_confirmed_and_asked_about_again(home):
    typed_amounts(home, -10)
    home.drop("good.csv", HEADER + "06/08/2026,CORNER SHOP,-12.00\n")
    home.update()
    [row] = home.rows("Review")
    home.put("Review", row["ID"], "Answer", "separate")
    home.update()
    assert (home.total().total.spent, home.total().total.status) == (10200, "Final")
    start_again(home)
    assert home.total().total.status == "Final"
    home.put("Answers", row["ID"], "Answer", None)
    home.update()
    assert home.total().total.status == "Withheld"
    home.put("Review", row["ID"], "Answer", "Separate")
    home.drop("third.csv", HEADER + "06/08/2026,CORNER SHOP,-13.00\n")
    home.update()
    assert home.total().total.status == "Withheld"  # one more row than was confirmed


def test_different_amounts_in_one_file_are_not_questioned(home):
    lines = "06/08/2026,CORNER SHOP,-1O.00\n06/08/2026,CORNER SHOP,-12.00\n"
    home.drop("bad.csv", HEADER + lines)
    home.update()
    [row] = home.rows("Review")
    home.put("Review", row["ID"], "Answer", -10)
    home.update()
    assert (home.total().total.spent, home.total().total.status) == (10200, "Final")


def test_a_changed_finished_month_is_named(home):
    home.put("Categories", "Utilities", "Type", "Income")
    warnings = home.update().warnings
    assert warnings == ["June 2026 was final with 80.00 spent. It is now 20.00."]
    home.put("Categories", "Utilities", "Type", "Expense")
    home.put("Rules", "CORNER", "Text", "SOMETHING ELSE")
    assert home.update().warnings == ["June 2026 was final with 20.00 spent. It is now withheld."]
    assert home.update().warnings == []


def test_only_the_owner_can_look_inside_the_folders(home):
    for name in ("inbox", "archive", "backups"):
        assert (home.folder / name).stat().st_mode & 0o777 == 0o700


@pytest.mark.parametrize("new", ["none", "{column: Pending, values: ['Maybe']}"])
def test_pending_rows_cannot_come_back_into_a_finished_month(home, new):
    header = "Posted,Description,Amount,Pending\n"
    old = "    leave_out: {column: Pending, values: ['Yes']}\n"
    path = home.folder / "settings.yaml"
    text = path.read_text(encoding="utf-8").replace("example-bank}", "[example-bank, other]}")
    other = (
        "  other:\n    date: {column: Posted, style: '%m/%d/%Y'}\n    description: Description\n"
    )
    other += "    amount: Amount\n    money_out: negative\n"
    path.write_text(text + other + old, encoding="utf-8")
    home.drop("later.csv", header + "06/20/2026,CORNER MARKET,-50.00,Yes\n")
    home.update()
    assert home.total().total.spent == 8000
    settings(home, old, f"    leave_out: {new}\n")
    with pytest.raises(Stop, match="gave 0 transactions before and gives 1 now"):
        home.update()


def test_a_spreadsheet_from_before_a_full_restart_is_refused(home):
    home.put("Budget", "Groceries", "Monthly amount", 250)
    home.update()
    copy = home.book.read_bytes()
    for name in ("KitchenTable.xlsx", "ledger.sqlite", "edits.jsonl"):
        (home.folder / name).unlink()
    home.update()
    home.book.write_bytes(copy)
    with pytest.raises(Stop, match="before you started again"):
        home.update()


def test_a_month_that_leaves_the_report_is_named(home):
    settings(home, "2026-06-01", "2026-07-01")
    [warning] = home.update().warnings
    assert warning.startswith("The report no longer includes June 2026. If you did not mean that")
    assert home.update().warnings == []


def test_a_save_in_the_last_moment_is_kept(home, monkeypatch):
    append = entered.append

    def save_then_append(path, entry):
        home.put("Transactions", "CITY POWER", "Notes", "Saved late")
        append(path, entry)

    monkeypatch.setattr(entered, "append", save_then_append)
    [warning] = home.update().warnings
    [kept] = (home.folder / "backups").glob("*-saved-during-update.xlsx")
    assert kept.name in warning
    saved = load_workbook(kept)["Transactions"].iter_rows(values_only=True)
    assert any("Saved late" in row for row in saved)
