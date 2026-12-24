# Roadmap

Last verified: 2026-12-23

**Next step:** K0-02, approve the design brief and the [proposed decisions](DECISIONS.md).

Each milestone leaves something usable. Status is `todo`, `doing`, `done`, or `blocked`. An item is `done` only when its check passes.

| Milestone | Result | Status |
|---|---|---|
| K0 Foundations | An agreed plan and a safe, empty project | `doing` |
| K1 First run | Made-up data goes from SimpleFIN's demo to an `hfk` report | `todo` |
| K2 One real account | One account runs beside Tiller | `todo` |
| K3 Match Tiller | All accounts agree with Tiller for two finished months | `todo` |
| K4 Amazon | Orders are imported and matched | `todo` |
| K5 Factory floor | Scheduled runs, a dashboard, and the first agent | `todo` |
| K6 Family ready | A family member can use it without Tiller | `todo` |

## K0 Foundations

| ID | Item | Done when | Status |
|---|---|---|---|
| K0-01 | Write the planning documentation | The documentation check passes | `done` |
| K0-02 | Approve or change the design brief and ADR-0002 through ADR-0006 | The brief is approved and no ADR is `proposed` | `todo` |
| K0-03 | Create the Python package, `ktf` command, tests, and privacy scan | Tests and the scan pass on a clean copy | `todo` |

## K1 First run

This milestone needs no subscription and uses no real data.

| ID | Item | Done when | Status |
|---|---|---|---|
| K1-01 | Create the database and run log | Importing the same data twice adds no duplicates | `todo` |
| K1-02 | Read SimpleFIN's demo data | Demo accounts and transactions are stored in exact cents | `todo` |
| K1-03 | Add category rules and a review list | Every demo transaction has a category or a review item | `todo` |
| K1-04 | Export the workbook | `hfk doctor` and `hfk scorecard` run on it, with matching totals | `todo` |

## K2 One real account

The maintainer must sign up for SimpleFIN and connect the account.

| ID | Item | Done when | Status |
|---|---|---|---|
| K2-01 | Check that the banks and cards you need are supported | Each is recorded as SimpleFIN or CSV | `todo` |
| K2-02 | Store the access URL in the Keychain | It appears in no file or log | `todo` |
| K2-03 | Import past data from a Tiller download | Totals by account and month match the download | `todo` |
| K2-04 | Compare the account with Tiller | One finished month agrees to the cent, or each difference is explained | `todo` |

## K3 Match Tiller

| ID | Item | Done when | Status |
|---|---|---|---|
| K3-01 | Add the CSV inbox for unsupported accounts | A repeated file adds nothing, and an unknown format stops with a clear message | `todo` |
| K3-02 | Connect the remaining accounts | Every account has a source and a cutover date | `todo` |
| K3-03 | Turn past Tiller categories into rules | Fewer than 10% of a month's transactions need review | `todo` |
| K3-04 | Run beside Tiller | Two finished months in a row agree to the cent, or each difference is explained | `todo` |

**Decision point:** after K3, decide whether Tiller is still needed. Consider keeping it through one renewal season.

## K4 Amazon

K4 can start any time after K1. It does not depend on the bank connection.

| ID | Item | Done when | Status |
|---|---|---|---|
| K4-01 | Read copied order text, using the existing cleanup rules | Made-up samples cover repeats, returns, replacements, and split shipments | `todo` |
| K4-02 | Match orders to charges | Linked amounts agree to the cent, and unclear cases go to review | `todo` |
| K4-03 | Compare with the current manual process | One finished month has the same total both ways | `todo` |
| K4-04 | Review Amazon's terms, then decide on browser-assisted capture | The decision is recorded | `todo` |

## K5 Factory floor

| ID | Item | Done when | Status |
|---|---|---|---|
| K5-01 | Build the dashboard | It shows a deliberately failed step and stale data correctly | `todo` |
| K5-02 | Schedule a daily run | It runs for 30 days with no unnoticed failure | `todo` |
| K5-03 | Add the category-suggestion agent | It beats a rules-only test, and nothing changes without approval | `todo` |
| K5-04 | Add the monthly summary agent | Every number in the summary matches an `hfk` report | `todo` |

Add one agent at a time. Keep it only if it saves work.

## K6 Family ready

| ID | Item | Done when | Status |
|---|---|---|---|
| K6-01 | Write guided setup with no Tiller step | A new folder reaches its first report | `todo` |
| K6-02 | Support the computers family members use | Install and secure token storage work on each | `todo` |
| K6-03 | Watch one family member set it up | They reach a report without help, and problems are recorded | `todo` |
| K6-04 | Decide whether to share it more widely | The decision covers support, license, and demand | `todo` |

## Not planned

- A hosted service that holds other people's data.
- A mobile app.
- Payments, transfers, or investment advice.
- Automatic sign-in to bank websites.
