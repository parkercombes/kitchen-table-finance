# Privacy

Last verified: 2026-12-23

These rules apply to everyone who works on Kitchen Table Finance, including AI assistants. The privacy scan and secure token storage are planned and do not exist yet.

## Never commit

- Real transactions, orders, balances, statements, or screenshots of them.
- Real names of household members, employers, or account numbers.
- Workbooks, CSV files, PDFs, or databases.
- Setup tokens, access URLs, passwords, or keys.
- Anyone's `settings.yaml`, `rules.yaml`, or `plan.csv`.

Use Alex, Sam, Example Bank, and round amounts in examples and tests.

## Where private data lives

Each household keeps its data in a private folder outside this repository. See [Two places](ARCHITECTURE.md#two-places). Back it up with encrypted storage.

## Who receives data

| Service | Receives | When |
|---|---|---|
| SimpleFIN Bridge | Your bank connection and the account data it passes along | Only if you sign up and connect a bank |
| AI provider | The details needed for one suggestion | Only if you turn on AI features |
| GitHub | Code and documentation | When a contributor pushes a change |

## Family members

Each person connects their own accounts in their own folder. Do not collect another person's bank sign-in, setup token, or access URL. When you ask for help, use made-up examples instead of real rows.

## If private data is committed

1. Stop pushing changes.
2. If a token was exposed, disable it in SimpleFIN immediately.
3. Remove the data from the repository's history. Deleting the file in a new commit is not enough.
4. Treat anything that was pushed to a public repository as public.
