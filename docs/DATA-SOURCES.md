# Data sources

Last verified: 2026-12-23

This page records what each source can supply. The SimpleFIN facts come from its published pages. No connection has been tested yet.

## SimpleFIN Bridge

SimpleFIN Bridge is the proposed source for bank and card transactions.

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
2. `ktf` exchanges the setup token for an access URL. A setup token works once.
3. `ktf` saves the access URL in the Keychain and uses it for later requests.

You can disable access from SimpleFIN at any time. If an exchange returns error 403, the token may already have been used by someone else, so `ktf` must tell you to disable it.

### Design effects

- Fetch once a day, and overlap each fetch by about five days to catch late items. The developer guide suggests this overlap.
- Treat every entry in the response's error list as a visible warning. A bank that needs a new login must not look like a quiet week.
- The protocol page is marked as a 2.0.0 draft, so keep SimpleFIN code separate from the other steps.

### Not yet known

- Whether your specific banks and cards work, and how much history they return.
- Whether one subscription may cover several households. The pages read do not say. Plan on one subscription for each household.

## Bank CSV files

CSV files are the free option and the fallback when SimpleFIN does not support a bank. You download a file and put it in `inbox/`.

- Each bank uses its own columns, so each needs a small format definition.
- Many files have no transaction ID or balance.
- Two-factor prompts make unattended downloads unreliable, so automatic bank website downloads are not planned.

## Amazon orders

Amazon stopped offering its Order History Reports in [March 2023](https://tinyapps.org/blog/202303250700_amazon_order_history_reports.html). The options are:

| Method | Good | Bad | Plan |
|---|---|---|---|
| Copy text from Your Orders | Works today | Manual, and order totals only | First |
| Request My Data export | A file from Amazon that includes order history | Can take from days to weeks | Use for backfill |
| Browser-assisted capture | Less copying | Breaks when pages change, and may conflict with Amazon's terms | Experiment after a terms review |

The maintainer's existing order-cleanup rules are the starting specification. The ones that affect totals are:

- Use one row for each order number, and remove repeats from overlapping copies.
- A return window is not a return.
- A $0.00 replacement order is not a new purchase.
- A return in progress keeps its original cost and marks the month as not final.

An order can be charged in several parts as it ships, so one order may match several card charges.

## Tiller

Tiller stays active during the build. It has two uses:

- **History:** a one-time import of past transactions and categories.
- **Comparison:** a downloaded copy that `ktf` checks its results against.

`ktf` opens the downloaded workbook as read-only.
