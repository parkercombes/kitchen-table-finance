# Data sources

Last verified: 2026-12-23

This page records what each source can supply. No source has been tested with `ktf` yet. The SimpleFIN facts come from its published pages.

## Bank CSV files

CSV files are the first source for bank and card transactions. Once a month, you download a file for each account and put it in that account's folder in `inbox/`. `ktf` does the rest.

### What makes CSV files hard

| Problem | How `ktf` handles it |
|---|---|
| Each bank uses different columns and date styles | A small format definition for each bank, tested with made-up rows |
| Some card files show purchases as positive amounts | The format definition states the sign |
| Many files have no transaction ID | Overlapping files are compared by account, date, amount, and description |
| Two identical purchases on one day are both real | Repeats inside one file are kept; only repeats across files are removed |
| A bank changes its file | The import stops and names the unexpected column |
| An amount cannot be read | The other rows are imported, and the amount goes to the review list with its file and line |
| A month is missed | Data health shows the gap |
| Many files have no balance | You enter the statement's ending balance, and `ktf` checks the total against it |

You sign in and download the files yourself. `ktf` does not sign in to bank websites.

### What to record

During K2 and K3, note the minutes spent downloading, the number of failed imports, and the number of corrections each month. These figures decide whether SimpleFIN is worth adding.

## Amazon orders

Amazon stopped offering its Order History Reports in [March 2023](https://tinyapps.org/blog/202303250700_amazon_order_history_reports.html). The options are:

| Method | Good | Bad | Plan |
|---|---|---|---|
| Copy text from Your Orders | Works today | Manual, and order totals only | First |
| Request My Data export | A file from Amazon that includes order history | Can take from days to weeks | Use for backfill |
| Browser-assisted capture | Less copying | Breaks when pages change, and may conflict with Amazon's terms | Experiment after a terms review |

These cleanup rules come from a manual routine the maintainer already uses. They are the starting specification for the import and its tests:

- Use one row for each order number, dated by when the order was placed. Remove repeats from overlapping copies.
- Copied text often prints an item's name twice. Keep one.
- Different items delivered separately under one order number are one order.
- The same item in separate deliveries with different return dates means more than one was bought. Keep the count.
- A return window is not a return.
- A return in progress keeps its original cost and marks the month as not final, because the copied text does not show the refund amount.
- A $0.00 replacement order is recorded but is not a new purchase.
- An order that has not arrived is included and marked as able to change.
- Only the order total is known. Never estimate a price for each item.

An order can be charged in several parts as it ships, so one order may match several card charges.

## Tiller

Tiller stays active during the build. It has two uses:

- **History:** a one-time import of past transactions and categories.
- **Comparison:** a downloaded copy that `ktf` checks its results against.

`ktf` opens the downloaded workbook as read-only.

## SimpleFIN Bridge

SimpleFIN Bridge is a paid service that could replace the downloads later. It is not part of the current plan. These notes support the [decision after K3](ROADMAP.md#k3-match-tiller).

| Topic | Published detail |
|---|---|
| Price | $1.50 a month or $15 a year, plus tax ([pricing](https://beta-bridge.simplefin.org/)) |
| Size | Up to 25 institutions and 25 apps ([pricing](https://beta-bridge.simplefin.org/)) |
| Updates | Intended for daily updates ([developer guide](https://beta-bridge.simplefin.org/info/developers)) |
| Requests | 24 or fewer a day; going well over can disable the token ([developer guide](https://beta-bridge.simplefin.org/info/developers)) |
| Date range | 90 days for each request ([developer guide](https://beta-bridge.simplefin.org/info/developers)) |
| History | Varies by institution ([developer guide](https://beta-bridge.simplefin.org/info/developers)) |
| Transaction IDs | Unique within one account only ([protocol](https://www.simplefin.org/protocol.html)) |

### How a connection works

1. You connect your banks on the SimpleFIN site and create a setup token.
2. `ktf` would exchange the setup token for an access URL. A setup token works once.
3. `ktf` would save the access URL in the macOS Keychain and use it for later requests.

You can disable access from SimpleFIN at any time. If an exchange returns error 403, the token may already have been used by someone else, so `ktf` would need to tell you to disable it.

### Design effects

- Fetch once a day, and overlap each fetch by about five days to catch late items. The developer guide suggests this overlap.
- Treat every entry in the response's error list as a visible warning. A bank that needs a new login must not look like a quiet week.
- The protocol page is marked as a 2.0.0 draft, so keep SimpleFIN code separate from the other steps.

### Not yet known

- Whether your specific banks and cards work, and how much history they return.
- Whether one subscription may cover several households. The pages read do not say. Plan on one subscription for each household.
