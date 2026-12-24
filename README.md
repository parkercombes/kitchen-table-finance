# Kitchen Table Finance

Last verified: 2026-12-23

Kitchen Table Finance (`ktf`) turns a household's bank files into a monthly budget. Amazon orders and more reports are planned. It does this without a Tiller subscription. Your data stays in a folder on your own computer.

**Status: first working version.** `ktf` imports CSV files, keeps your edits in a spreadsheet, and shows a monthly budget. It has been tested only with made-up data, so do not rely on it for real decisions yet. The [roadmap](docs/ROADMAP.md) records progress.

This is the page for a made-up household:

| June 2026 (Final) | Budget | Spent | Left |
|---|---:|---:|---:|
| Rent | 1,000.00 | 1,000.00 | 0.00 |
| Utilities | 75.00 | 60.00 | +15.00 |
| Groceries | 200.00 | 170.30 | +29.70 |
| Dining | 40.00 | 50.00 | -10.00 |
| Fun | 50.00 | 20.00 | +30.00 |
| **Total** | **1,365.00** | **1,300.30** | **+64.70** |

## Why it exists

[household-finance-kit](https://github.com/parkercombes/household-finance-kit) (`hfk`) already answers "am I inside my budget?", but it needs a Tiller workbook, which means a subscription of about $80 a year. That is hard to ask of a family member who is just starting to budget.

`ktf` is a fresh start that covers the whole path, from collecting the data to showing the reports. It needs neither Tiller nor `hfk`.

| Need | Today | With `ktf` |
|---|---|---|
| Bank and card transactions | Tiller | CSV files you download from each bank, at no cost |
| Amazon orders (planned) | Copied by hand, then reformatted | An import step that reads the copied text, with less copying later |
| Categories and budget | Tiller | A spreadsheet you work in, with rules and a short list to review |
| Budget reports | `hfk` | Built in, on a local web page |

## Who it is for

1. The maintainer's household, running beside Tiller until the two agree.
2. Family members, each with their own private folder and their own bank files.
3. Other households, if the first two work out.

## What it will not do

- Move money, pay bills, or give financial advice.
- Store or ask for a bank or Amazon password.
- Write to a Tiller workbook.
- Get around a login check, two-factor prompt, or CAPTCHA. A person handles those.

## Try it

You need Python 3.10 or newer. Use made-up files while you learn how it works.

1. In a copy of this repository, install `ktf`:

   ```bash
   python3 -m venv .venv
   .venv/bin/python -m pip install -e .
   ```

2. Make a private folder outside the repository and outside any cloud-synced folder, such as `~/KitchenTableFinance`.
3. In that folder, save a file named `settings.yaml` that describes your accounts and the columns in each bank's file:

   ```yaml
   history_start: 2026-06-01
   closing_day: 10
   accounts:
     - name: Checking
       format: example-bank
   formats:
     example-bank:
       date: {column: Date, style: "%m/%d/%Y"}
       description: Description
       amount: Amount
       money_out: negative
   ```

   Unknown settings are refused, so that a typing mistake is noticed. These choices cover other banks:

   - Use `money_out: positive` if the bank shows purchases as positive numbers.
   - The [date codes](https://docs.python.org/3/library/datetime.html#format-codes) describe how the bank writes a date.
   - If the file marks pending transactions, add a line such as `leave_out: {column: Status, values: ["Pending"]}` to the format. Put quotes around each value.
   - If the bank changes its columns later, add a second format and list both, as in `format: [example-bank, example-bank-new]`. If one format has `leave_out` and another does not need it, add `leave_out: none` to the other.

4. Run the first update. It creates `KitchenTable.xlsx` and an `inbox/` folder for each account:

   ```bash
   .venv/bin/ktf --home ~/KitchenTableFinance update
   ```

5. Put each bank's CSV file in its folder, such as `inbox/Checking/`.
6. In the spreadsheet, fill in the `Categories`, `Rules`, and `Budget` sheets. Leave the ID of a new category blank. Green headings mark the columns you can change.
7. Save and close the spreadsheet, then run the update again. Answer anything on the `Review` sheet and repeat. You can correct an answer later on the `Answers` sheet.
8. Optional: Show the budget in your browser. Press Control-C to stop.

   ```bash
   .venv/bin/ktf --home ~/KitchenTableFinance serve
   ```

If an update stops, its message says what to fix, and nothing is saved until you fix it. Back up `settings.yaml`, `archive/`, and `edits.jsonl`. Everything else can be recreated.

## Work on the code

In a copy of this repository, set up the project and run every check:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
scripts/check.sh
```

The last line of a good run is `All checks passed`.

## Documentation

- [Design brief](docs/DESIGN-BRIEF.md): the goal, principles, and limits.
- [Architecture](docs/ARCHITECTURE.md): the parts, how data moves, and the rules that protect it.
- [Roadmap](docs/ROADMAP.md): what gets built, in what order, and how each step is judged done.
- [Data sources](docs/DATA-SOURCES.md): what CSV files, Amazon, Tiller, and SimpleFIN can and cannot supply.
- [Decisions](docs/DECISIONS.md): choices made, choices proposed, and open questions.
- [Privacy](docs/PRIVACY.md): what must stay out of this repository, and who receives data.
- [Working with AI](docs/WORKING-WITH-AI.md): how tasks are handed over, what an assistant may read, and what agents may do.
- [Agent instructions](AGENTS.md): rules for AI assistants working in this repository.

Kitchen Table Finance is not affiliated with Tiller, SimpleFIN, or Amazon.
