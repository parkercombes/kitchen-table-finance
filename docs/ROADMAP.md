# Roadmap

Last verified: 2026-12-24

**Next step:** K2-01, which checks what the main checking account's CSV download offers. It starts when the maintainer says so.

Each milestone leaves something usable. Status is `todo`, `doing`, `done`, or `blocked`. An item is `done` only when its check passes.

| Milestone | Result | Status |
|---|---|---|
| K0 Foundations | An agreed plan and a safe, empty project | `done` |
| K1 First run | A made-up bank CSV file becomes a first budget report | `done` |
| K2 One real account | One bank's CSV files run beside Tiller | `todo` |
| K3 Match Tiller | All accounts agree with Tiller for two finished months, and all four reports work | `todo` |
| K4 Amazon | Orders are imported and matched | `todo` |
| K5 Factory floor | Automatic runs, a dashboard, and the first agent | `todo` |
| K6 Family ready | A family member can use it without Tiller | `todo` |

## K0 Foundations

| ID | Item | Done when | Status |
|---|---|---|---|
| K0-01 | Write the planning documentation | The documentation check passes | `done` |
| K0-02 | Approve or change the design brief and ADR-0002 through ADR-0006 | The brief is approved and no ADR is `proposed` | `done` |
| K0-03 | Create the Python package, `ktf` command, and `scripts/check.sh` | The tests, privacy scan, and documentation check pass on a clean copy | `done` |
| K0-04 | Run the checks on every pull request, and protect `main` | A pull request with a deliberately failing test cannot be merged | `done` |
| K0-05 | Add deny rules and the cloud session hook | Each blocked action is refused, and a broken test sends the session back | `done` |
| K0-06 | Write the K1 acceptance tests, with made-up data | The maintainer has read and approved each test, and the tests fail because K1 is not built | `done` |

## K1 First run

This milestone needs no subscription and uses no real data. It is handed over as one task and returns as one pull request. See [How a task is handed over](WORKING-WITH-AI.md#how-a-task-is-handed-over).

| ID | Item | Done when | Status |
|---|---|---|---|
| K1-01 | Create the database, run log, and edit log | Importing the same data twice adds no duplicates, and a deleted database rebuilds with the same totals and edits | `done` |
| K1-02 | Read CSV files from `inbox/`, using a format definition | Two made-up banks with different columns and signs import in exact cents, overlapping files add no duplicates, and reordered columns change nothing | `done` |
| K1-03 | Add category rules and a review list | Every demo transaction has a category or a review item | `done` |
| K1-04 | Create the spreadsheet and read edits back from it | A category change survives an update, sorting changes nothing, a renamed category keeps its history, and a changed amount or missing row is flagged | `done` |
| K1-05 | Show the monthly budget report in the spreadsheet and on a local web page | Both show the same totals, which match hand-calculated totals for the demo data. The total is withheld when a file is missing, an amount cannot be read, or a transaction has no category, and a missing expected bill is named | `done` |

## K2 One real account

The maintainer chose the main checking account as the first one, and downloads its CSV files. The files stay on the maintainer's computer, and coding sessions do not open them.

| ID | Item | Done when | Status |
|---|---|---|---|
| K2-00 | Turn on the sandbox and block coding sessions from the private folder | A test command cannot read a dummy file in that folder | `done` |
| K2-01 | List the banks and cards you need and check what each CSV download offers | Each one's columns, history, and limits are recorded privately | `todo` |
| K2-02 | Add the first real bank's format and the statement balance check | One finished month matches the statement's ending balance | `todo` |
| K2-03 | Import past data from a Tiller download | Totals by account and month match the download | `todo` |
| K2-04 | Compare the account with Tiller | One finished month agrees to the cent, or each difference is explained | `todo` |

## K3 Match Tiller

| ID | Item | Done when | Status |
|---|---|---|---|
| K3-01 | Add a format definition for each remaining bank | Each imports a finished month, and an unknown format stops with a clear message | `todo` |
| K3-02 | Import the remaining accounts | Every account has a source and a cutover date | `todo` |
| K3-03 | Turn past Tiller categories into rules | Fewer than 10% of a month's transactions need review | `todo` |
| K3-04 | Run beside Tiller | Two finished months in a row agree to the cent, or each difference is explained | `todo` |
| K3-05 | Add the categories, balances, and data health reports | Totals agree across reports, and stale or unreviewed data is labeled | `todo` |
| K3-06 | Compare the monthly budget with the maintainer's current reports | One finished month agrees, or each difference is explained | `todo` |

**SimpleFIN decision:** use the time, failed imports, and corrections recorded in K2 and K3 to decide whether to add SimpleFIN. It can also be decided sooner if CSV files prove unworkable.

### Optional: SimpleFIN

This path is not scheduled. It starts only if the SimpleFIN decision is yes.

- Each household would set up and pay for its own SimpleFIN account, and paste a setup token into `ktf` once. No household's connection would carry another's data.
- CSV files would keep working for anyone who does not want a subscription.
- `ktf` would protect the saved access URL like a password, and stay within SimpleFIN's daily request limit.

[Data sources](DATA-SOURCES.md#simplefin-bridge) has the details.

### Tiller

**Tiller decision:** decide whether Tiller is still needed. Consider keeping it through one renewal season.

## K4 Amazon

K4 can start any time after K1. It does not depend on real bank data.

| ID | Item | Done when | Status |
|---|---|---|---|
| K4-01 | Read copied order text, using the existing cleanup rules | Made-up samples cover every [cleanup rule](DATA-SOURCES.md#amazon-orders) | `todo` |
| K4-02 | Match orders to charges | Linked amounts agree to the cent, and unclear cases go to review | `todo` |
| K4-03 | Compare with the current manual process | One finished month has the same total both ways | `todo` |
| K4-04 | Review Amazon's terms, then decide on browser-assisted capture | The decision is recorded | `todo` |

## K5 Factory floor

| ID | Item | Done when | Status |
|---|---|---|---|
| K5-01 | Build the dashboard | It shows a deliberately failed step and stale data correctly | `todo` |
| K5-02 | Process new files in `inbox/` automatically, and remind you when a download is due | It runs for 30 days with no unnoticed failure | `todo` |
| K5-03 | Add the category-suggestion agent | It beats a rules-only test, and nothing changes without approval | `todo` |
| K5-04 | Add the monthly summary agent | Every number in the summary matches a report | `todo` |

Add one agent at a time. Keep it only if it saves work.

## K6 Family ready

| ID | Item | Done when | Status |
|---|---|---|---|
| K6-01 | Write guided setup with no Tiller step | A new folder reaches its first report | `todo` |
| K6-02 | Support the computers family members use | Install, first import, and spreadsheet edits work on each | `todo` |
| K6-03 | Watch one family member set it up | They reach a report without help, and problems are recorded | `todo` |
| K6-04 | Decide whether to share it more widely | The decision covers support, license, and demand | `todo` |

## Not planned

- A hosted service that holds other people's data.
- A mobile app.
- Payments, transfers, or investment advice.
- Automatic sign-in to bank websites.
