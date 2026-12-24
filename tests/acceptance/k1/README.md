# K1 acceptance tests

Status: **approved by the maintainer on 2026-12-23.** The tests are locked against editing.

These tests decide when milestone K1 is finished. Nothing they describe is built yet, so they all fail today. Nobody changes them to make them pass.

## The made-up household

The household has a checking account and a credit card. It has one finished month, June 2026. The two bank files use different column names and date styles, and the credit card's file shows purchases as positive amounts.

| Line | Transactions | Budget | Spent | Difference |
|---|---|---|---|---|
| Rent | 1,000.00 | 1,000.00 | 1,000.00 | 0.00 |
| Utilities | 60.00 | 75.00 | 60.00 | +15.00 |
| Groceries | 80.10 + 40.20 + 50.00 | 200.00 | 170.30 | +29.70 |
| Dining | 25.00 + 25.00 | 40.00 | 50.00 | -10.00 |
| Fun | 30.00 - 10.00 refund | 50.00 | 20.00 | +30.00 |
| **Total** | | **1,365.00** | **1,300.30** | **+64.70** |

Pay of 3,000.00 is income. The 200.00 credit card payment appears in both files and is a transfer, so neither counts as spending. The two 25.00 meals are identical and both real.

## What must be true

| Test | In plain words |
|---|---|
| 1 | The two bank files produce exactly the table above. |
| 2 | The local web page shows the same totals. Without its private address, it shows nothing. |
| 3 | Importing the same files again changes nothing. |
| 4 | A file that overlaps an earlier one adds only the new transaction. |
| 5 | A bank can reorder its columns without changing any number. |
| 6 | If a bank renames a column, the import stops and names the file and the missing column. |
| 7 | If some amounts cannot be read, everything else is still imported. Each unreadable amount goes to the review list with its file, line, and original text, and June's total is withheld. Once you type the correct amounts, the total appears. |
| 8 | An unknown merchant goes to the review list, and June's total is withheld. Once you answer, the total appears. |
| 9 | If the credit card has no transactions for June, usually because nobody downloaded its file, June's total is withheld. The message names the credit card and says it has no transactions. If you did not use the credit card that month, answer "No activity" on the review sheet and the total appears. If the file turns up later, its transactions are still counted. |
| 10 | Your category change and note survive later updates, even if you sort the sheet. |
| 11 | Renaming a category keeps its past transactions, rule, and budget. |
| 12 | If someone changes a bank amount or deletes a row, the update stops and names the transaction. |
| 13 | If the database and spreadsheet are deleted, both are rebuilt with the same totals and edits. |
| 14 | If an expected bill does not arrive, a note names it. The total is still shown. |
| 15 | With five missing bills, June shows three notes and says that there are two more. |
| 16 | Before the month ends, the report says "So far". Until the 10th of the next month, it says "Not final". |
| 17 | Transactions before the household's start date stay out of the reports. |
| 18 | Raising July's budget does not change June's. |
| 19 | If the spreadsheet is open in Excel, the update stops and asks you to close it. |
| 20 | Original bank files and earlier copies of the spreadsheet are kept. |

## Choices these tests fix in place

- Each account has its own folder in `inbox/`, such as `inbox/Checking/`, because two accounts at one bank have identical columns.
- An account counts as missing for a month when it has no transactions in that month and you have not answered "No activity". A file that stops partway through a month is not caught until statement balances are added in K2.
- You correct an unreadable amount by typing it in the `Answer` column of the `Review` sheet, with the same plus or minus sign the bank uses.
- The commands are `ktf update` and `ktf serve`.
- The sheet and column names are the ones used in [conftest.py](conftest.py).
