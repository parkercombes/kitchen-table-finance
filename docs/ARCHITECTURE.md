# Architecture

Last verified: 2026-12-23

This page describes the planned design. Nothing here is built yet. The reasons behind the main choices are in [Decisions](DECISIONS.md).

## The main idea

`ktf` is a collector that sits in front of `hfk`. In `hfk`, only the source layer reads Tiller's file format. The budget calculations use a neutral ledger. So `ktf` writes a workbook with the sheets and columns `hfk` expects, and `hfk` reads it without changes.

```text
 SimpleFIN    Bank CSV    Amazon orders      Tiller download
     |            |             |            (read-only check)
     +------------+-------------+                   |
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
            6. Export    ktf-ledger.xlsx
                  v
            7. Report    hfk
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
  settings.yaml        accounts, owners, cutover dates
  rules.yaml           category rules
  plan.csv             budget plan rows
  inbox/               files waiting to be imported
  archive/             original files after import
  ledger.sqlite        the database
  out/                 the exported workbook and reports
```

## The steps

| Step | Does | Stops when |
|---|---|---|
| Collect | Gets new data from SimpleFIN or `inbox/` and saves the original unchanged | A source reports an error or a file format is not recognized |
| Normalize | Converts to one transaction format and skips records already stored | An amount, date, or account cannot be read |
| Categorize | Applies rules and puts anything unmatched on the review list | Never; unmatched items wait for review |
| Match | Links Amazon orders to card charges | Never; uncertain links wait for review |
| Reconcile | Checks balances, and compares each account with Tiller | A difference has no explanation |
| Export | Writes `ktf-ledger.xlsx` | Review items remain in the months being exported |
| Report | Runs `hfk` on the exported workbook | `hfk doctor` finds a problem |

Each step can be run again safely. Running a step twice on the same input gives the same result.

## Data model

The database is a single SQLite file.

| Table | One row for each | Main fields |
|---|---|---|
| `raw_records` | Item received | Source, received time, original content, content hash |
| `accounts` | Account | Name, institution, owner, class, source, cutover date |
| `transactions` | Posted transaction | Account, source ID, date, description, amount in cents, category |
| `balances` | Balance reading | Account, date, amount in cents |
| `categories` | Category | Name, group, type (`Expense`, `Income`, or `Transfer`) |
| `orders` | Amazon order | Order number, date, total in cents, items, return status |
| `order_links` | Order-to-charge match | Order, transaction, amount in cents, confidence |
| `review_items` | Question for a person | Reason, suggestion, answer, answered time |
| `job_runs` | Step run | Step, start, end, status, counts, message |

## Rules for correct numbers

- **Money is whole cents.** Amounts are parsed as exact decimals, never floating point.
- **Signs match `hfk`.** Money out is negative and money in is positive. SimpleFIN uses the same convention.
- **Duplicates are blocked by ID.** A SimpleFIN transaction ID is unique only within its account, so the key is source, account, and transaction ID. Bank CSV files often have no ID, so possible duplicates go to review instead of being dropped.
- **Pending transactions are left out.** They can change before they post.
- **Each account has a cutover date.** Imported Tiller history supplies the days before it, and the new source supplies the days from it onward. The two never overlap in the ledger.
- **Tiller data after the cutover date is for comparison only.**
- **An Amazon purchase counts once.** If the card is connected, card charges are the spending and orders only add detail. If the card is not connected, orders are the spending. An account uses one mode at a time.
- **Unfinished months are labeled.** They are never presented as final.

## The exported workbook

`ktf` creates `out/ktf-ledger.xlsx` from scratch each time. It contains the columns that `hfk` requires, plus the optional ones `hfk` uses:

| Sheet | Columns |
|---|---|
| `Transactions` | `Date`, `Description`, `Category`, `Amount`, `Account`, `Transaction ID`, `Account ID`, `Institution`, `Full Description` |
| `Categories` | `Category`, `Group`, `Type` |
| `Balance History` | `Date`, `Account`, `Balance`, `Account ID`, `Institution`, `Type`, `Class` |
| `HFK Plan` | The plan columns, filled from `plan.csv` |

The plan lives in `plan.csv` because the workbook is replaced on every export. The filename avoids the word "Tiller" so that nobody confuses it with a real Tiller workbook. The `files.tiller_glob` setting in `hfk` points to it.

The [`hfk` schema page](https://github.com/parkercombes/household-finance-kit/blob/master/docs/TILLER-SCHEMA.md) is the authority for these columns.

## Where agents fit

Most steps are ordinary code, because the same input must always give the same totals. An AI agent is useful where a judgment is needed, and a person approves the result.

| Work | Done by |
|---|---|
| Fetching, parsing, arithmetic, duplicate checks, reconciliation | Code |
| Suggesting a category for a new merchant | Agent suggests, person approves, then it becomes a rule |
| Suggesting which charges belong to an unclear order | Agent suggests, person approves |
| Explaining a mismatch or a changed file format | Agent investigates and reports |
| Writing a plain-language monthly summary | Agent writes; every number comes from an `hfk` report |

Agents cannot change totals, delete records, contact a bank, or answer review items. AI features are off by default, because using one can send transaction details to an AI provider.

## The dashboard

The dashboard is the "factory floor" view. It is a local web page, available only on `127.0.0.1`, that reads the run log and shows:

- Each step's status, last run, and record counts.
- The age of each account's data.
- The number of items waiting for review.
- Whether each account agrees with Tiller.

It displays real state from `job_runs`, so a quiet dashboard means nothing is running.

## Security and privacy

- The SimpleFIN access URL works like a password. It is stored in the macOS Keychain, never in a file, log, or error message. Windows storage is decided before the family milestone.
- SimpleFIN access is read-only. You sign in to banks on SimpleFIN's site, so `ktf` never sees a bank password.
- `ktf` never writes to a Tiller workbook.
- Tests use invented people, banks, and amounts.
- `.gitignore` blocks common financial file types. It is a safety net, so check what you are committing.

## Technology

| Part | Choice |
|---|---|
| Language | Python 3.10 or newer, matching `hfk` |
| Storage | SQLite |
| Workbook output | `openpyxl` |
| Reports | `hfk`, pinned to a released version |
| Scheduling | `launchd` on macOS, added after manual runs are reliable |
| Dashboard | Local HTML page served by Python |
