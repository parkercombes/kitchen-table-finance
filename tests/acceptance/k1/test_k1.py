"""K1 acceptance tests. README.md explains each one in plain language.

Do not change these after the maintainer approves them. If one looks wrong, stop and say why.
"""

import re
import subprocess
import sys
import urllib.error
import urllib.request

import pytest

from .conftest import CARD_JUNE, CHECKING_JUNE

# Budget, spent, and difference in cents, worked out by hand in README.md.
JUNE = {
    "Rent": (100000, 100000, 0),
    "Utilities": (7500, 6000, 1500),
    "Groceries": (20000, 17030, 2970),
    "Dining": (4000, 5000, -1000),
    "Fun": (5000, 2000, 3000),
    "Total": (136500, 130030, 6470),
}
EXTRA = "06/28/2026,MYSTERY SHOP,-15.00\n"


def bill(name, text, amount):
    return {
        "Name": name,
        "Text to match": text,
        "Usual amount": amount,
        "Months due": "all",
        "Start month": "2026-06",
    }


def test_01_two_banks_make_one_exact_budget(june):
    assert june.month() == JUNE
    assert june.total_status() == "Final"


def test_02_the_web_page_shows_the_same_totals_and_is_private(june):
    command = [sys.executable, "-m", "ktf", "--home", str(june.folder), "serve"]
    command += ["--today", "2026-07-15", "--no-open"]
    server = subprocess.Popen(command, stdout=subprocess.PIPE, text=True)
    try:
        line = server.stdout.readline()
        found = re.search(r"(http://127\.0\.0\.1:\d+/)([\w-]{16,})/", line)
        assert found, line
        page = urllib.request.urlopen(found[0], timeout=10).read().decode()
        for shown in ("170.30", "1,300.30", "+64.70", "-10.00"):
            assert shown in page
        for guess in (found[1], found[1] + "wrong-address-wrong/"):
            with pytest.raises(urllib.error.HTTPError) as refused:
                urllib.request.urlopen(guess, timeout=10)
            assert refused.value.code in (403, 404)
    finally:
        server.terminate()
        server.wait(timeout=10)


def test_03_importing_the_same_file_twice_changes_nothing(june):
    before = june.bank_rows()
    june.drop("Checking", "june-again.csv", CHECKING_JUNE)
    june.drop("Credit card", "june.csv", CARD_JUNE)
    june.update()
    assert june.bank_rows() == before
    assert june.month() == JUNE


def test_04_overlapping_files_add_only_what_is_new(june):
    overlap = (
        "Posted,Merchant,Charge\n"
        "2026-06-08,NOODLE HOUSE,25.00\n"
        "2026-06-08,NOODLE HOUSE,25.00\n"
        "2026-06-15,BOOK NOOK,30.00\n"
        "2026-06-29,NOODLE HOUSE,12.00\n"
    )
    before = len(june.bank_rows())
    june.drop("Credit card", "late-june.csv", overlap)
    june.update()
    assert len(june.bank_rows()) == before + 1
    assert june.month()["Dining"] == (4000, 6200, -2200)


def test_05_a_bank_may_reorder_its_columns(new_home):
    lines = [line.split(",") for line in CHECKING_JUNE.splitlines()]
    reordered = "\n".join(f"{amount},{day},{text}" for day, text, amount in lines) + "\n"
    new_home.drop("Checking", "june.csv", reordered)
    new_home.drop("Credit card", "june.csv", CARD_JUNE)
    new_home.update()
    assert new_home.month() == JUNE


def test_06_a_renamed_column_stops_the_import(june):
    before = june.bank_rows()
    june.drop("Checking", "july.csv", "Date,Description,Value\n07/01/2026,CORNER MARKET,-5.00\n")
    message = june.update_stops()
    assert "july.csv" in message
    assert "Amount" in message
    assert june.bank_rows() == before


def test_07_unreadable_amounts_are_flagged_and_the_rest_is_imported(new_home):
    unreadable = "06/27/2026,CORNER MARKET,-5.O0\n06/28/2026,BOOK NOOK,-1O.00\n"
    new_home.drop("Checking", "june.csv", CHECKING_JUNE + unreadable)
    new_home.drop("Credit card", "june.csv", CARD_JUNE)
    new_home.update()
    assert len(new_home.bank_rows()) == 12  # every readable row, and neither unreadable one
    questions = sorted(row["Question"] for row in new_home.rows("Review"))
    assert len(questions) == 2
    for clues in (("line 8", "CORNER MARKET", "-5.O0"), ("line 9", "BOOK NOOK", "-1O.00")):
        [question] = [q for q in questions if clues[0] in q]
        assert all(clue in question for clue in ("june.csv", *clues))
    assert new_home.month()["Total"][1:] == (None, None)
    assert "Withheld" in new_home.total_status()
    [problem] = new_home.messages("Problem")
    assert "amount" in problem.lower()

    def type_the_amounts(rows):
        return [{**r, "Answer": -5 if "line 8" in r["Question"] else -10} for r in rows]

    new_home.edit("Review", type_the_amounts)
    new_home.update()
    assert new_home.rows("Review") == []
    assert new_home.month()["Groceries"] == (20000, 17530, 2470)
    assert new_home.month()["Fun"] == (5000, 3000, 2000)
    assert new_home.month()["Total"] == (136500, 131530, 4970)


def test_08_an_unknown_merchant_goes_to_review_and_withholds_the_total(new_home):
    new_home.drop("Checking", "june.csv", CHECKING_JUNE + EXTRA)
    new_home.drop("Credit card", "june.csv", CARD_JUNE)
    new_home.update()
    [question] = new_home.rows("Review")
    assert "MYSTERY SHOP" in question["Question"]
    assert new_home.month()["Total"][1:] == (None, None)
    assert "Withheld" in new_home.total_status()
    [problem] = new_home.messages("Problem")
    assert "category" in problem.lower()

    new_home.edit("Review", lambda rows: [{**row, "Answer": "Fun"} for row in rows])
    new_home.update()
    assert new_home.rows("Review") == []
    assert new_home.month()["Fun"] == (5000, 3500, 1500)
    assert new_home.month()["Total"] == (136500, 131530, 4970)


def test_09_a_missing_credit_card_file_withholds_the_total(new_home):
    new_home.drop("Checking", "june.csv", CHECKING_JUNE)
    new_home.update()
    assert new_home.month()["Total"][1:] == (None, None)
    assert "Withheld" in new_home.total_status()
    [problem] = new_home.messages("Problem")
    assert "Credit card" in problem
    assert "no transactions" in problem.lower()
    [question] = new_home.rows("Review")
    assert "Credit card" in question["Question"]
    assert "2026-06" in question["Question"]

    new_home.edit("Review", lambda rows: [{**row, "Answer": "No activity"} for row in rows])
    new_home.update()
    assert new_home.rows("Review") == []
    assert new_home.month()["Total"] == (136500, 118030, 18470)
    assert new_home.total_status() == "Final"

    # The answer never hides real spending if the file turns up later.
    new_home.drop("Credit card", "june.csv", CARD_JUNE)
    new_home.update()
    assert new_home.month() == JUNE


def test_10_my_category_change_survives_even_if_i_sort_the_sheet(june):
    def move_power_and_sort(rows):
        for row in rows:
            if row["Description"] == "CITY POWER":
                row["Category"] = "Fun"
                row["Notes"] = "Tickets"
        return sorted(rows, key=lambda row: row["Description"])

    before = june.bank_rows()
    june.edit("Transactions", move_power_and_sort)
    june.update()
    june.update()
    [changed] = [r for r in june.rows("Transactions") if r["Description"] == "CITY POWER"]
    assert (changed["Category"], changed["Notes"]) == ("Fun", "Tickets")
    assert june.month()["Utilities"] == (7500, 0, 7500)
    assert june.month()["Fun"] == (5000, 8000, -3000)
    assert june.bank_rows() == before


def test_11_renaming_a_category_keeps_its_history(june):
    def rename(rows):
        return [{**r, "Name": "Food shop"} if r["Name"] == "Groceries" else r for r in rows]

    june.edit("Categories", rename)
    june.update()
    month = june.month()
    assert month["Food shop"] == JUNE["Groceries"]
    assert "Groceries" not in month
    assert month["Total"] == JUNE["Total"]


@pytest.mark.parametrize("damage", ["amount changed", "row deleted"])
def test_12_damaged_bank_data_is_reported_and_not_saved(june, damage):
    def spoil(rows):
        if damage == "row deleted":
            return [row for row in rows if row["Description"] != "CITY POWER"]
        return [{**r, "Amount": -6} if r["Description"] == "CITY POWER" else r for r in rows]

    good = june.book.read_bytes()
    june.edit("Transactions", spoil)
    assert "CITY POWER" in june.update_stops()
    june.book.write_bytes(good)
    june.update()
    assert june.month() == JUNE


def test_13_the_database_can_be_deleted_and_rebuilt(june):
    def recategorize(rows):
        return [{**r, "Category": "Fun"} if r["Description"] == "CITY POWER" else r for r in rows]

    june.edit("Transactions", recategorize)
    june.update()
    before = (june.month(), june.rows("Transactions"), june.rows("Rules"), june.rows("Budget"))
    (june.folder / "ledger.sqlite").unlink()
    june.book.unlink()
    june.update()
    after = (june.month(), june.rows("Transactions"), june.rows("Rules"), june.rows("Budget"))
    assert after == before


def test_14_a_missing_expected_bill_is_named(june):
    bills = [bill("Water", "CITY WATER", 30), bill("Power", "CITY POWER", 60)]
    june.edit("Expected bills", lambda _: bills)
    june.update()
    [note] = june.messages("Note")
    assert "Water" in note
    assert june.month() == JUNE


def test_15_at_most_three_notes_are_shown(june):
    june.edit("Expected bills", lambda _: [bill(f"Bill {n}", f"NONE {n}", 10) for n in range(5)])
    june.update()
    assert len(june.messages("Note")) == 3
    assert "2 more" in june.total_status()


@pytest.mark.parametrize(
    ("today", "status"), [("2026-06-26", "So far"), ("2026-07-09", "Not final until 2026-07-10")]
)
def test_16_a_month_is_not_final_before_the_10th(june, today, status):
    june.update(today=today)
    assert june.month() == JUNE
    assert june.total_status() == status


def test_17_months_before_the_history_start_are_left_out(june):
    june.drop("Checking", "may.csv", "Date,Description,Amount\n05/30/2026,CORNER MARKET,-9.00\n")
    june.update()
    assert "2026-05" not in {row["Month"] for row in june.rows("Monthly")}
    assert june.month() == JUNE


def test_18_a_new_budget_does_not_change_past_months(june):
    raised = {"Category": "Groceries", "Monthly amount": 250, "Start month": "2026-07"}
    june.edit("Budget", lambda rows: [*rows, raised])
    june.drop("Checking", "july.csv", "Date,Description,Amount\n07/03/2026,CORNER MARKET,-5.00\n")
    june.update()
    assert june.month() == JUNE
    assert june.month("2026-07")["Groceries"] == (25000, 500, 24500)


def test_19_an_open_spreadsheet_stops_the_update(june):
    before = june.book.read_bytes()
    (june.folder / "~$KitchenTable.xlsx").write_text("open in Excel")
    assert "close" in june.update_stops().lower()
    assert june.book.read_bytes() == before


def test_20_original_files_and_earlier_spreadsheets_are_kept(june):
    kept = [p.read_text(encoding="utf-8") for p in (june.folder / "archive").rglob("*.csv")]
    assert sorted(kept) == sorted([CHECKING_JUNE, CARD_JUNE])
    assert not list((june.folder / "inbox").rglob("*.csv"))

    earlier = june.book.read_bytes()
    june.update()
    assert earlier in [p.read_bytes() for p in (june.folder / "backups").glob("*.xlsx")]
