# Design brief

Last verified: 2026-12-23

Status: **approved 2026-12-23.** This brief is the source of truth for scope. If another page disagrees with it, fix the page, or change the brief and record why in [Decisions](DECISIONS.md).

## The problem

The maintainer's earlier project, `household-finance-kit` (`hfk`), gives useful budget reports but requires a Tiller subscription. Family members who are starting out should not need one. Collecting Amazon orders also takes manual copying and cleanup.

## The goal

A household can go from its own bank and Amazon data to clear budget reports, on its own computer, with a short routine each month and no Tiller subscription.

## Goals in order

1. **Personal and fun to build.** It runs for the maintainer's household, with a dashboard that shows the work happening.
2. **Trustworthy.** It agrees with Tiller before anyone relies on it.
3. **Shareable.** A family member can set it up with their own accounts.

## Principles

1. **Public code, private data.** This repository holds no real financial data.
2. **Read-only.** `ktf` cannot move money or change a Tiller workbook.
3. **Stop when unsure.** Missing or conflicting data is shown, never guessed.
4. **Same input, same totals.** Code makes the numbers.
5. **AI is optional.** Everything needed for a report works without it.
6. **People approve judgments.** New categories and unclear matches wait for a person.
7. **Stand alone.** `ktf` needs no other finance tool to collect data or show reports.
8. **One household, one folder.** Family members do not see each other's data unless they choose to share it.

## Success measures

| Measure | Target |
|---|---|
| Agreement with Tiller | Two finished months in a row, to the cent or explained |
| Monthly time, including CSV downloads | 30 minutes or less |
| Data service cost | $0 with CSV files |
| Family setup | One family member reaches a report without help |

## Out of scope

- Hosting other people's data.
- Payments, transfers, trading, or financial advice.
- Automatic sign-in to bank websites.
- Matching every `hfk` feature. Settle-up between two people, renewals, and retirement can be considered after the family milestone.
- A mobile app.
