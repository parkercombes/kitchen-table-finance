# Architecture

Last verified: 2026-12-23

This page describes the planned design. So far only an empty `ktf` command exists. The reasons behind the main choices are in [Decisions](DECISIONS.md).

## The main idea

`ktf` is one self-contained program. It collects data, cleans it, stores it in a local database, and shows reports from that database. People work in a spreadsheet that `ktf` creates and keeps in step with the database. It does not depend on Tiller or `household-finance-kit`.

```text
        Bank CSV files    Amazon orders      Tiller download
              |                 |            (read-only check)
              +---+-------------+                   |
                  v                                 |
            1. Collect   keep the original          |
                  v                                 |
            2. Normalize one format, no duplicates  |
                  v                                 |
            3. Categorize  rules, then review       |
                  v                                 |
            4. Match     orders to card charges     |
                  v                                 |
            5. Reconcile <--------------------------+
                  v
            6. Publish   spreadsheet and local web page
                  |
                  +--> your edits return at step 3
```

Every step records its result in a run log. A local dashboard shows that log.

## Two places

| Place | Holds | Never holds |
|---|---|---|
| This repository | Code, documentation, made-up test data | Real transactions, names, balances, or account numbers |
| A private folder, one per household | Settings, imported files, the database, reports | Passwords or access tokens |

`ktf` finds the private folder through `--home` or `KTF_HOME`. The folder should be outside this repository and outside cloud-synced folders, because file syncing can damage a database that is in use.

```text
KitchenTableFinance/
  settings.yaml        accounts, owners, cutover dates, history start, closing day
  KitchenTable.xlsx    the spreadsheet you work in
  inbox/               files waiting to be imported, in one folder per account
  archive/             original files after import
  edits.jsonl          a log of everything a person entered or changed
  ledger.sqlite        the database, which can be rebuilt
  backups/             earlier copies of the spreadsheet
  out/                 saved reports
```

## The steps

| Step | Does | Stops when |
|---|---|---|
| Collect | Reads new files from `inbox/` by column name and saves the originals unchanged | A file format is not recognized, or an expected column is missing |
| Normalize | Converts to one transaction format and skips records already stored | A column is missing, or a date or account cannot be read. An unreadable amount goes to the review list, and the other rows continue |
| Categorize | Reads your spreadsheet edits, applies rules, and puts anything unmatched on the review list | The spreadsheet cannot be read, or bank data in it was changed |
| Match | Links Amazon orders to card charges | Never; uncertain links wait for review |
| Reconcile | Checks balances, and compares each account with Tiller | A difference has no explanation |
| Publish | Updates the spreadsheet and the report page | The spreadsheet is open or has edits not yet read; a month's total is withheld if money is unaccounted for |

New sources plug in at the Collect step. Adding SimpleFIN later would not change the steps after Normalize.

Each step can be run again safely. Running a step twice on the same input gives the same result.

## Rebuilding the database

The database can be deleted and rebuilt with the same totals. Two things make that possible:

- **`archive/`** keeps every imported file unchanged, including the Tiller history download.
- **`edits.jsonl`** records everything a person enters: category changes, notes, rules, budgets, expected bills, review answers, and statement balances. Entries are only added, never changed or removed.

Each transaction's ID is worked out from its source data, so a rebuild gives it the same ID and the logged edits still match. Back up both, along with `settings.yaml`. The database and the spreadsheet can be recreated from them.

## Data model

The database is a single SQLite file. Transactions, rules, and budgets refer to a category by its ID, not its name, so renaming a category keeps its history.

| Table | One row for each | Main fields |
|---|---|---|
| `raw_records` | Item received | Source, received time, original content, content hash |
| `accounts` | Account | Name, institution, owner, class, source, cutover date |
| `transactions` | Posted transaction | Account, source ID, date, description, amount in cents, category |
| `balances` | Balance reading | Account, date, amount in cents |
| `category_rules` | Rule | Text to match, category, date added |
| `budget_targets` | Budget target | Category or group, monthly amount in cents, start month |
| `expected_bills` | Bill you expect | Name, text to match, usual amount in cents, months due, start and end month |
| `categories` | Category | ID, name, group, type (`Expense`, `Income`, or `Transfer`) |
| `orders` | Amazon order | Order number, date, total in cents, items, return status |
| `order_links` | Order-to-charge match | Order, transaction, amount in cents, confidence |
| `review_items` | Question for a person | Reason, suggestion, answer, answered time |
| `job_runs` | Step run | Step, start, end, status, counts, message |

## Rules for correct numbers

The failures to fear are totals that look right and are not. These rules make problems visible.

- **Money is whole cents.** Amounts are parsed as exact decimals, never floating point.
- **Signs are consistent.** Money out is negative and money in is positive. Each bank's format definition converts its files to this convention.
- **Overlapping files do not double-count.** If a bank supplies transaction IDs, the key is source, account, and ID. Otherwise `ktf` counts identical rows in each file and keeps the highest count, so two real purchases that look alike both survive. Unclear cases go to review.
- **Totals are checked against statements.** You enter each statement's ending balance, and the transactions must explain the change since the last one.
- **Pending transactions are left out.** They can change before they post.
- **Each account has a cutover date.** Imported Tiller history supplies the days before it, and the new source supplies the days from it onward. The two never overlap in the ledger.
- **Tiller data after the cutover date is for comparison only.**
- **An Amazon purchase counts once.** If the card's transactions are imported, card charges are the spending and orders only add detail. If they are not, orders are the spending. An account uses one mode at a time.
- **Columns are read by name, never by position.** A bank that reorders its file must not put the wrong values in the right places.
- **Blank never means zero.** If an account's file, a balance, or a bill on the `Expected bills` sheet is missing, the report names it.
- **No total is shown while money is unaccounted for.** For a finished month, the total is withheld if an account's data is missing, a statement difference is unexplained, an amount cannot be read, or a transaction has no category. The report says what to fix. If an account was not used that month, you confirm that on the review list.
- **A month closes on the 10th of the next month.** Late charges are common, so the result is not final before then. The day can be changed in `settings.yaml`. An unfinished month shows spending so far, with no projection.
- **Reports start at the household's history start date.** Averages, trends, and comparisons never use earlier months.

## The spreadsheet

`KitchenTable.xlsx` is where people see and change things:

| Sheet | You can change | `ktf` controls |
|---|---|---|
| `Transactions` | Category and notes | Date, description, amount, account, and ID |
| `Review` | Your answer to each question | The question and suggestion |
| `Budget` | Everything | Nothing |
| `Expected bills` | Everything | Nothing |
| `Categories` | Everything | Nothing |
| `Rules` | Everything | Nothing |
| `Monthly` | Nothing | The monthly budget report |

An update works in this order:

1. `ktf` checks that the spreadsheet is closed. If it is open, the update stops and asks you to close it.
2. It saves a backup copy.
3. It reads your edits and matches rows by ID, so sorting and filtering are safe.
4. It compares bank data with the database. If an amount, date, or account was changed, or a row is missing, it lists the differences and stops.
5. It adds your permitted edits to `edits.jsonl`, then saves them in the database.
6. It writes a new spreadsheet and replaces the old one only after the new one is complete.

A budget line with no spending is kept until you confirm that it should go. It may be paid from somewhere `ktf` cannot see. To rename a category, change its name on the `Categories` sheet and leave its ID alone.

Because the file is rewritten, `ktf` does not keep charts, formatting, or sheets that you add. Put those in a separate workbook. In Google Sheets, you upload the file to work on it and download it before the next update.

## Reports

Reports read directly from the database. Version 1 has four:

| Report | Answers |
|---|---|
| Monthly budget | Am I inside my plan this month, and where am I over? |
| Categories | Where did the money go, and how does that compare with earlier months? |
| Balances | What is in each account, and how current is that figure? |
| Data health | Is anything missing, stale, or waiting for review? |

Budget targets are set on the spreadsheet's `Budget` sheet. Each target names a category or group, a monthly amount, and the month it starts. A target change adds a new entry, so past months keep the target they had.

Every budget comparison uses one sign: plus means under budget, and minus means over budget.

Each month shows at most one blocking problem and three notes, with the most important first. A count shows how many more there are, and Data health lists them all. Too many warnings teach people to ignore them.

Reports calculate totals in one shared module. The spreadsheet, the web page, the monthly summary, and any CSV download all use it, so they cannot disagree. Transfers between your own accounts are not counted as spending or income.

## Where agents fit

Most steps are ordinary code, because the same input must always give the same totals. An AI agent is useful where a judgment is needed, and a person approves the result.

| Work | Done by |
|---|---|
| Fetching, parsing, arithmetic, duplicate checks, reconciliation | Code |
| Suggesting a category for a new merchant | Agent suggests, person approves, then it becomes a rule |
| Suggesting which charges belong to an unclear order | Agent suggests, person approves |
| Explaining a mismatch or a changed file format | Agent investigates and reports |
| Writing a plain-language monthly summary | Agent writes; every number comes from a report |

Agents cannot change totals, delete records, contact a bank, or answer review items. AI features are off by default, because using one can send transaction details to an AI provider.

## The dashboard

The dashboard is the "factory floor" view. It shares the local web page with the reports, which is available only on `127.0.0.1`. It reads the run log and shows:

- Each step's status, last run, and record counts.
- The age of each account's data.
- The number of items waiting for review.
- Whether each account agrees with Tiller.

It displays real state from `job_runs`, so a quiet dashboard means nothing is running.

## Security and privacy

- You sign in to your bank and download the files yourself, so `ktf` never sees a bank password and holds no access token.
- Delete CSV files from your Downloads folder after import. `ktf` keeps the original in `archive/`.
- The local web page answers only on `127.0.0.1`, and its address includes a random token made for each run. Other computers and other websites cannot read the reports. Another program on the same computer still might, so close `ktf` when you finish.
- `ktf` never writes to a Tiller workbook.
- Tests use invented people, banks, and amounts.
- `.gitignore` blocks common financial file types. It is a safety net, so check what you are committing.

## Technology

| Part | Choice |
|---|---|
| Language | Python 3.10 or newer |
| Storage | SQLite |
| Spreadsheet | An `.xlsx` file, read and written with `openpyxl` |
| Tiller comparison | `openpyxl`, read-only |
| Scheduling | `launchd` on macOS, added after manual runs are reliable |
| Reports and dashboard | Local HTML pages served by Python |
