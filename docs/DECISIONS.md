# Architecture Decision Records

Last verified: 2026-12-23

This log follows the same format as [household-finance-kit](https://github.com/parkercombes/household-finance-kit/blob/master/docs/DECISIONS.md). It records choices where a real alternative was rejected. `proposed` records are recommendations that need the maintainer's approval before code depends on them.

| ADR | Decision | Status |
|---|---|---|
| [ADR-0001](#adr-0001-tiller-stays-on-as-the-fallback) | Tiller stays on as the fallback | accepted |
| [ADR-0002](#adr-0002-ktf-is-a-separate-collector-that-reuses-hfk) | `ktf` is a separate collector that reuses `hfk` | proposed |
| [ADR-0003](#adr-0003-simplefin-first-csv-as-the-fallback) | SimpleFIN first, CSV as the fallback | proposed |
| [ADR-0004](#adr-0004-code-makes-numbers-agents-make-suggestions) | Code makes numbers, agents make suggestions | proposed |
| [ADR-0005](#adr-0005-data-lives-in-sqlite-in-a-private-folder) | Data lives in SQLite in a private folder | proposed |
| [ADR-0006](#adr-0006-amazon-starts-with-copied-text) | Amazon starts with copied text | proposed |

## ADR-0001: Tiller stays on as the fallback

Status: accepted
Date: 2026-12-23

### Context

`ktf` is an experiment. The maintainer's household depends on working budget reports.

### Decision

Tiller keeps running while `ktf` is built. `ktf` compares its results with a downloaded, read-only copy.

### Consequences

Nothing breaks if `ktf` fails. The household pays for both services during the overlap.

## ADR-0002: `ktf` is a separate collector that reuses `hfk`

Status: proposed
Date: 2026-12-23

### Context

`hfk` is released and tested, and only its source layer reads Tiller's format. Adding SimpleFIN to `hfk` would mix an experiment into a released tool. Starting over would repeat finished work.

### Decision

`ktf` collects and cleans data, then writes a workbook in the format `hfk` already reads.

### Consequences

`hfk` needs no changes. `ktf` must keep up with that format, so a test runs `hfk` on a `ktf` export. If `ktf` proves itself, `hfk` could later read its data directly.

## ADR-0003: SimpleFIN first, CSV as the fallback

Status: proposed
Date: 2026-12-23

### Context

Signing in to bank websites with a script is fragile and would expose bank passwords. SimpleFIN Bridge offers read-only access for less than a Tiller subscription.

### Decision

Use SimpleFIN for the accounts it supports, and downloaded CSV files for the rest.

### Consequences

There is still a small yearly cost, and support for each bank must be tested. CSV keeps a free path open.

## ADR-0004: Code makes numbers, agents make suggestions

Status: proposed
Date: 2026-12-23

### Context

A wrong total can look believable. AI output can vary between runs, and using an AI provider can send private data off the computer.

### Decision

Code does all fetching, arithmetic, and checking. Agents may suggest categories and matches or explain problems. A person approves each suggestion. AI features are off by default.

### Consequences

Totals are repeatable and testable, and `ktf` works without AI. The "factory" has more ordinary programs than agents.

## ADR-0005: Data lives in SQLite in a private folder

Status: proposed
Date: 2026-12-23

### Context

Automatic collection needs reliable duplicate checks and a run history. A spreadsheet does not enforce either one.

### Decision

Store data in one SQLite file, in a private folder outside this repository.

### Consequences

There is no server to run. People cannot edit the data like a spreadsheet, so review needs its own page or command.

## ADR-0006: Amazon starts with copied text

Status: proposed
Date: 2026-12-23

### Context

Amazon has no quick order export. Browser automation breaks easily and may conflict with Amazon's terms.

### Decision

Start by importing text copied from Your Orders. Consider browser-assisted capture only after a terms review.

### Consequences

Collection stays manual at first, but cleanup and matching improve right away.

## Open questions

| ID | Question | Needed before |
|---|---|---|
| Q-01 | Are ADR-0002 through ADR-0006 approved? | K0-03 |
| Q-02 | Which one bank or card should be connected first? | K2 |
| Q-03 | Will the owner of each Amazon card connect it, or should orders supply the spending? | K4 |
| Q-04 | May transaction descriptions be sent to an AI provider for suggestions? | K5 |
| Q-05 | Do family members use Mac, Windows, or both? | K6 |
| Q-06 | Which license applies? `hfk` uses MIT. | Sharing |
