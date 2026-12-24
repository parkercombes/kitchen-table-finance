# Privacy

Last verified: 2026-12-23

These rules apply to everyone who works on Kitchen Table Finance, including AI assistants. `scripts/privacy_scan.py` checks for common mistakes, but a clean scan does not prove that a file is safe to publish.

## Never commit

- Real transactions, orders, balances, statements, or screenshots of them.
- Real names of household members, employers, or account numbers.
- Workbooks, CSV files, PDFs, or databases.
- Setup tokens, access URLs, passwords, or keys.
- Anyone's `settings.yaml`, `edits.jsonl`, or `KitchenTable.xlsx`.

Use Alex, Sam, Example Bank, and round amounts in examples and tests.

## Add your own terms to the scan

Put real names, employers, and other private words in a file named `.privacy-denylist`, one on each line. Git ignores the file, and the scan reports only the location of a match, never the word. The checks on GitHub cannot see this file, so run `scripts/check.sh` before you push.

## Where private data lives

Each household keeps its data in a private folder outside this repository. See [Two places](ARCHITECTURE.md#two-places). Back it up with encrypted storage.

## Who receives data

| Service | Receives | When |
|---|---|---|
| AI provider, inside `ktf` | The details needed for one suggestion | Only if you turn on AI features |
| AI provider, building `ktf` | Code, documentation, and made-up data | During a coding session |
| GitHub | Code and documentation | When a contributor pushes a change |

## Family members

Each person downloads and imports their own files in their own folder. Do not collect another person's bank sign-in, setup token, or access URL. When you ask for help, use made-up examples instead of real rows.

## If private data is committed

1. Stop pushing changes.
2. If a token was exposed, disable it with the service that issued it immediately.
3. Remove the data from the repository's history. Deleting the file in a new commit is not enough.
4. Treat anything that was pushed to a public repository as public.
