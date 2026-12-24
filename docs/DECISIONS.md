# Architecture Decision Records

Last verified: 2026-12-23

This log follows the same format as [household-finance-kit](https://github.com/parkercombes/household-finance-kit/blob/master/docs/DECISIONS.md). It records choices where a real alternative was rejected. `proposed` records are recommendations that need the maintainer's approval before code depends on them.

| ADR | Decision | Status |
|---|---|---|
| [ADR-0001](#adr-0001-tiller-stays-on-as-the-fallback) | Tiller stays on as the fallback | accepted |
| [ADR-0002](#adr-0002-ktf-stands-alone-reports-included) | `ktf` stands alone, reports included | accepted |
| [ADR-0003](#adr-0003-csv-downloads-first-simplefin-decided-later) | CSV downloads first, SimpleFIN decided later | accepted |
| [ADR-0004](#adr-0004-code-makes-numbers-agents-make-suggestions) | Code makes numbers, agents make suggestions | accepted |
| [ADR-0005](#adr-0005-a-spreadsheet-to-work-in-a-database-behind-it) | A spreadsheet to work in, a database behind it | accepted |
| [ADR-0006](#adr-0006-amazon-starts-with-copied-text) | Amazon starts with copied text | accepted |
| [ADR-0007](#adr-0007-safeguards-first-then-larger-tasks) | Safeguards first, then larger tasks | accepted |
| [ADR-0008](#adr-0008-withhold-a-total-that-cannot-be-trusted) | Withhold a total that cannot be trusted | accepted |
| [ADR-0009](#adr-0009-work-everything-out-again-on-each-update) | Work everything out again on each update | accepted |
| [ADR-0010](#adr-0010-ask-when-a-typed-amount-may-be-counted-twice) | Ask when a typed amount may be counted twice | accepted |

## ADR-0001: Tiller stays on as the fallback

Status: accepted
Date: 2026-12-23

### Context

`ktf` is an experiment. The maintainer's household depends on working budget reports.

### Decision

Tiller keeps running while `ktf` is built. `ktf` compares its results with a downloaded, read-only copy.

### Consequences

Nothing breaks if `ktf` fails. The household pays for both services during the overlap.

## ADR-0002: `ktf` stands alone, reports included

Status: accepted
Date: 2026-12-23

### Context

The maintainer's earlier project, `household-finance-kit` (`hfk`), already produces budget reports, and `ktf` could have fed it a workbook in Tiller's format. That would have saved work, but tied `ktf` to a second project and to a file format designed around Tiller. The maintainer chose a clean start.

### Decision

`ktf` collects, stores, and reports on its own. It does not depend on `hfk`, and it does not write a Tiller-style workbook.

### Consequences

A family member installs one program. The database and reports can be designed for this job. The cost is building reports again, so version 1 has only four. Lessons from `hfk` can guide the design, and its reports can serve as a comparison during testing.

## ADR-0003: CSV downloads first, SimpleFIN decided later

Status: accepted
Date: 2026-12-23

### Context

SimpleFIN Bridge could supply bank data automatically for about $15 a year plus tax. Starting with it would hide how hard the free path really is. The maintainer chose to try the free path first.

### Decision

Bank and card data comes from CSV files that a person downloads. SimpleFIN is not built now. After K3, the maintainer decides whether to add it, based on the time, failed imports, and corrections recorded during K2 and K3.

### Consequences

There is no subscription, no access token to protect, and no outside service holding a bank connection. Someone must download files each month, and each bank needs its own format definition. The Collect step stays separate so that another source can be added.

## ADR-0004: Code makes numbers, agents make suggestions

Status: accepted
Date: 2026-12-23

### Context

A wrong total can look believable. AI output can vary between runs, and using an AI provider can send private data off the computer.

### Decision

Code does all fetching, arithmetic, and checking. Agents may suggest categories and matches or explain problems. A person approves each suggestion. AI features are off by default.

### Consequences

Totals are repeatable and testable, and `ktf` works without AI. The "factory" has more ordinary programs than agents.

## ADR-0005: A spreadsheet to work in, a database behind it

Status: accepted
Date: 2026-12-23

### Context

People already know how to use a spreadsheet. But one bad sort or deleted row can change totals without warning, and overlapping bank files need reliable duplicate checks. A database handles those checks well but is hard for most people to open and edit.

### Decision

Use both. People work in a spreadsheet, where they fix categories, set budgets, and answer review questions. One SQLite file in the private folder is the working record behind it. `ktf` reads permitted edits from the spreadsheet and flags any change to bank data instead of accepting it.

The original bank files and an add-only log of every edit are kept, so the database can always be rebuilt.

### Consequences

A damaged spreadsheet can be rebuilt from the database, and a damaged database from the files and the edit log. The backup that matters is small and readable. Keeping the two in step takes more work to build and test. Because `ktf` rewrites the spreadsheet, custom charts belong in a separate file.

## ADR-0006: Amazon starts with copied text

Status: accepted
Date: 2026-12-23

### Context

Amazon has no quick order export. Browser automation breaks easily and may conflict with Amazon's terms.

### Decision

Start by importing text copied from Your Orders. Consider browser-assisted capture only after a terms review.

### Consequences

Collection stays manual at first, but cleanup and matching improve right away.

## ADR-0007: Safeguards first, then larger tasks

Status: accepted
Date: 2026-12-23

### Context

An assistant can now work through a long task without step-by-step direction, but nobody watches each command. Anthropic's [updated Claude Code practices](https://claude.dev/blog/rethinking-claude-code-best-practices/) recommend moving that oversight into tests, automatic checks, and limits on what a session can reach.

### Decision

Set up the safeguards before writing features. The maintainer approves acceptance tests first, then hands over milestone K1 as one task that returns as one pull request. Cloud sessions use made-up data only. The maintainer makes every merge decision.

Parallel sessions, scheduled coding agents, and team review products are not used for now, because the early work is sequential.

### Consequences

The first feature arrives later, and the acceptance tests need careful reading. In return, the maintainer reviews a few clear examples and one result instead of many small steps.

## ADR-0008: Withhold a total that cannot be trusted

Status: accepted
Date: 2026-12-23

### Context

In the maintainer's earlier finance tools, the serious errors looked like believable numbers, not failures. A label such as "not final" is easy to miss, and people act on the number beside it.

### Decision

For a finished month, `ktf` shows no total while money is unaccounted for. It names the problem instead. Missing data is never treated as zero, and a month does not close until the 10th of the next month.

An unreadable amount does not stop an import. `ktf` imports the other rows, puts the unreadable one on the review list, and withholds that month's total until a person supplies the amount. A missing column still stops the import, because then no row in the file can be trusted.

An account with no transactions in a finished month also withholds the total, because `ktf` cannot tell an unused account from a missing file. A person can answer "No activity" on the review list. If transactions for that month arrive later, they are counted.

### Consequences

A household sometimes waits for an answer or has to fix something first. Warnings are limited to one blocking problem and three notes a month, so that they stay worth reading.

## ADR-0009: Work everything out again on each update

Status: accepted
Date: 2026-12-23

### Context

An update could add only what is new, or calculate the whole ledger again. Adding only what is new is faster. But a database that has been updated many times could then differ from one rebuilt from the original files, and nobody would notice.

### Decision

Each update calculates everything again from `settings.yaml`, `archive/`, and `edits.jsonl`. Category rules therefore apply to every month, except where a person chose the category.

### Consequences

A rebuild always gives the same totals as an update, and a new rule also fixes older transactions. In return, changing a rule can change the total of a finished month. When a bank changes its columns, the old format must stay in `settings.yaml` beside the new one, because the old files are still read. Updates slow down as history grows.

## ADR-0010: Ask when a typed amount may be counted twice

Status: accepted
Date: 2026-12-23

### Context

A person types an amount that a file did not show clearly. A later file can then give a different amount for the same account, day, and description. It may be the same purchase or a second one, and `ktf` cannot tell. Counting both could give a wrong total that looks right.

### Decision

`ktf` asks on the `Review` sheet and withholds a finished month's total until a person answers. For one purchase, the person changes the typed amount to match the bank's. For two purchases, the person answers "Separate".

### Consequences

A person sometimes answers one more question. If another such row arrives later, `ktf` asks again.

## Open questions

| ID | Question | Needed before |
|---|---|---|
| Q-02 | Which one bank or card should be imported first? | K2 |
| Q-03 | Will the owner of each Amazon card supply its CSV files, or should orders supply the spending? | K4 |
| Q-04 | May transaction descriptions be sent to an AI provider for suggestions? | K5 |
| Q-05 | Do family members use Mac, Windows, or both? | K6 |
| Q-06 | Which license applies? `hfk` uses MIT. | Sharing |
| Q-07 | Is the CSV routine good enough, or should SimpleFIN be added? | End of K3 |
| Q-08 | Which spreadsheet program does each person use? Google Sheets needs an upload and a download for each update. | K6 |
