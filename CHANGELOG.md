# Changelog

This project follows the Keep a Changelog format.

## [Unreleased]

### Added

- Planning documentation: design brief, architecture, roadmap, data sources, decisions, privacy, and working with AI.
- An empty `ktf` command, and `scripts/check.sh`, which runs the tests, style check, privacy scan, and documentation check.
- The same checks on every pull request.
- Rules that block risky actions in coding sessions, and a hook that keeps a cloud session working while checks fail.
- Acceptance tests for K1, approved by the maintainer and locked against editing.
- SimpleFIN as an optional path in the roadmap, with one account for each household.

### Changed

- An unreadable amount will be flagged for review instead of stopping the import (ADR-0008).
- A person will be able to confirm that an account had no activity in a month (ADR-0008).
- `ktf` now stands alone and will include its own reports, instead of feeding `household-finance-kit` (ADR-0002).
- Bank data starts with CSV downloads; SimpleFIN is a decision for later (ADR-0003).
- People will work in a spreadsheet, with a database behind it (ADR-0005).
- The approach to calculations and agents (ADR-0004) and to Amazon orders (ADR-0006) is accepted.
- The design brief is approved.
- Safeguards and approved tests come before features, and K1 is handed over as one task (ADR-0007).
- A finished month's total is withheld while money is unaccounted for (ADR-0008).
- The database can be rebuilt from the original files and a log of edits (ADR-0005).
- Added a list of expected bills, so that a missing one can be named.
- Added rules for missing data, closing a month, history start, renamed categories, Amazon cleanup, and the local web page.
